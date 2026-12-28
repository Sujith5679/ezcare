import asyncio
import json
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..api.accounts import rate_limit
from ..api.reports import details, extract_upload, summaries
from ..database import connect, consent, record_summary
from ..rag.retrieval import aeducation
from ..services.discovery.contracts import PLACES, SPECIALTIES, Preferences
from ..services.discovery.search import search
from ..services.terminology import lookup
from ..services.workspace import visits
from ..agents.safety import CONTROL, IDENTIFIERS


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Query(Arguments):
    query: str = Field(min_length=3, max_length=200)


class EvidenceQuery(Query):
    scope: Literal["education", "guideline", "interaction"] = "education"
    published_after: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class Place(Arguments):
    place: Literal[tuple(PLACES)]
    specialty: Literal[tuple(SPECIALTIES)] | None = None
    radius_km: float = Field(default=5, ge=0.5, le=15)


PRIVATE = {"patient_profile", "medical_history", "patient_medications", "medical_reports", "report_ocr",
           "appointments", "symptom_intake", "health_tracking", "clinical_summaries"}
TOOLS = {
    "medical_knowledge": (EvidenceQuery, "Find local evidence for medical definitions, guidelines, or requests for sources."),
    "medication_information": (Query, "Look up a medication by exact name or RxCUI in the local RxNorm subset."),
    "terminology_lookup": (Query, "Look up a laboratory term by exact LOINC code or long common name."),
    "hospital_search": (Place, f"Find publicly listed hospitals and clinics. Public cities: {', '.join(PLACES)}."),
    "doctor_search": (Place, f"Find mapped doctor practices. Public cities: {', '.join(PLACES)}."),
    "patient_profile": (Arguments, "Show the signed-in patient's own profile in a local card."),
    "medical_history": (Arguments, "Show the signed-in patient's own medical history, follow-ups and appointments locally."),
    "patient_medications": (Arguments, "Show the signed-in patient's own medication records locally."),
    "medical_reports": (Arguments, "Read the signed-in patient's saved report fields locally."),
    "report_ocr": (Arguments, "Run local extraction on the latest uploaded report and display the transcription locally."),
    "appointments": (Arguments, "Read local in-app appointments. Booking, rescheduling and cancellation require a user confirmation in Appointments."),
    "symptom_intake": (Arguments, "Show recent structured symptom entries on the current account. Intake submission happens in the workspace."),
    "health_tracking": (Arguments, "Show recent recorded measurements on the current account."),
    "clinical_summaries": (Arguments, "Show status of the signed-in doctor's authorized clinical drafts. For an individual summary open that consultation."),
}


def schemas(include_private):
    return [
        {"type": "function", "function": {"name": name, "description": description,
            "parameters": model.model_json_schema()}}
        for name, (model, description) in TOOLS.items() if include_private or name not in PRIVATE
    ]


def private(name, actor):
    if actor.role == "guest" and name == "medical_reports":
        with connect() as db:
            row = db.execute("SELECT * FROM guest_reports WHERE session=? AND expires>unixepoch() ORDER BY expires DESC LIMIT 1",
                             (actor.session,)).fetchone()
        if not row:
            return {"label": "Temporary reports", "notice": "Open Reports to upload a fictional report for this guest session."}
        report = json.loads(row["extraction"])
        return {"label": "Temporary report", "notice": "These are transcribed values and source locations. Check uncertain text against the original.",
                "items": [{"title": row["label"], "findings": report["findings"][:8], "corrections": report.get("corrections", {}),
                           "pages": [{"number": page["number"], "method": page["method"],
                                      "text": "\n".join(line["text"] for line in page["lines"])[:1300]}
                                     for page in report["pages"][:3]]}]}
    if actor.id and name == "appointments":
        with connect() as db:
            rows = visits(db, actor)
        return {"label": "Your in-app appointments", "action": "appointments", "items": [
            {"title": row["patient"] if actor.role == "doctor" else row["doctor"],
             "note": f'{datetime.fromtimestamp(row["starts"], UTC):%Y-%m-%d %H:%M UTC} · {row["status"]}'}
            for row in rows[:8]]}
    if actor.role == "doctor" and name == "clinical_summaries":
        with connect() as db:
            rows = db.execute("""SELECT d.kind,d.state,d.revision FROM clinical_drafts d
                JOIN care_requests c ON d.care=c.id AND c.state='accepted'
                JOIN health_profiles p ON p.id=c.profile
                JOIN consents s ON s.patient=p.owner AND s.scope='records' AND s.grantee='self' AND s.granted=1
                JOIN professional_profiles physician ON physician.doctor=c.doctor AND physician.status IN ('verified','demo')
                WHERE c.doctor=? AND d.doctor_visible=1 ORDER BY d.created DESC LIMIT 15""", (actor.id,)).fetchall()
        return {"label": "Your clinical draft queue", "action": "clinical-drafts", "items": [
            {"title": row["kind"].replace("_", " ").capitalize(), "note": f'{row["state"]} · version {row["revision"]}'}
            for row in rows]}
    if not actor.id or actor.role != "patient":
        return {"label": "Your records", "notice": "Sign in with a patient account to see local records."}
    with connect() as db:
        if not db.execute("SELECT 1 FROM sessions WHERE id=? AND user_id=? AND expires>unixepoch()",
                          (actor.session, actor.id)).fetchone() or not consent(db, actor.id, "records"):
            return {"label": "Your records", "notice": "Enable local record consent in your patient dashboard."}
        if name == "patient_profile":
            row = db.execute("SELECT name,email,demo FROM users WHERE id=?", (actor.id,)).fetchone()
            return {"label": "Your profile", "items": [dict(row)]}
        if name in {"health_tracking", "symptom_intake"}:
            tracking = name == "health_tracking"
            query = ("SELECT kind AS title,value||' '||unit AS note FROM tracked_health WHERE profile=? ORDER BY observed DESC"
                     if tracking else "SELECT duration AS title,description AS note FROM symptom_intakes WHERE profile=? ORDER BY created DESC")
            return {"label": "Your measurements" if tracking else "Your symptom intake",
                    "action": "tracking" if tracking else "symptoms",
                    "items": [dict(row) for row in db.execute(query + " LIMIT 8", (actor.id,))]}
        if name == "medical_reports":
            reports = summaries(db, actor.id, saved=True)
            items = []
            for report in reports[:3]:
                row = db.execute("SELECT * FROM reports WHERE id=? AND patient=? AND saved=1",
                                 (report["id"], actor.id)).fetchone()
                if not row:
                    continue
                item = details(row)
                view = {"id": item["id"], "title": item["label"], "findings": item["findings"][:8],
                        "corrections": item["corrections"]}
                items.append(view)
            return {"label": "Your reports", "items": items}
        kinds = ("medication",) if name == "patient_medications" else ("history", "followup", "appointment")
        rows = record_summary(db, actor.id, kinds)
        return {"label": "Your medications" if name == "patient_medications" else "Your medical history",
                "items": [item for subgroup in rows.values() for item in subgroup]}


async def private_result(name, actor):
    if name != "report_ocr":
        return private(name, actor)
    if actor.role == "guest":
        return private("medical_reports", actor)
    label = "Report transcription"
    if not actor.id or actor.role != "patient":
        return {"label": label, "notice": "Sign in with a patient account to use local OCR."}
    def authorized(db):
        return consent(db, actor.id, "records") and db.execute(
            "SELECT 1 FROM sessions WHERE id=? AND user_id=? AND expires>unixepoch()",
            (actor.session, actor.id),
        ).fetchone()
    with connect() as db:
        if not authorized(db):
            return {"label": label, "notice": "Enable local record consent in your patient dashboard."}
        row = db.execute("""
            SELECT r.id,r.label,f.mime,f.body FROM reports r JOIN report_files f ON f.report=r.id
            WHERE coalesce(r.profile,r.patient)=? AND (r.saved=1 OR r.created>unixepoch()-86400)
            ORDER BY r.created DESC,r.rowid DESC LIMIT 1
        """, (actor.id,)).fetchone()
    if not row:
        return {"label": label, "notice": "Upload a fictional report to run local OCR."}
    try:
        rate_limit(f"ocr_tool:{actor.id}", 4, 60)
        extracted = await extract_upload(row["body"], row["mime"])
    except (TimeoutError, OSError, ValueError, RuntimeError, ArithmeticError):
        return {"label": label, "notice": "Local extraction was unavailable. Check the file or open it from Reports."}
    with connect() as db:
        if not authorized(db) or not db.execute(
            "SELECT 1 FROM reports WHERE id=? AND patient=? AND (saved=1 OR created>unixepoch()-86400)",
            (row["id"], actor.id),
        ).fetchone():
            return {"label": label, "notice": "The report or consent is no longer available."}
    pages = [
        {"number": page["number"], "method": page["method"],
         "text": "\n".join(line["text"] for line in page["lines"])[:1500]}
        for page in extracted["pages"]
    ]
    return {"label": label, "notice": "Fresh transcription. Confirm the values against the original before use.",
            "items": [{"id": row["id"], "title": row["label"], "findings": extracted["findings"][:8],
                       "pages": pages}]}


async def tool_call(name, wire, *, allow_private, purpose):
    definition = TOOLS.get(name)
    if not definition or (name in PRIVATE and not allow_private):
        return {"status": "unavailable"}, None
    try:
        args = definition[0].model_validate_json(wire)
        if name in PRIVATE:
            # Every outcome uses the same provider payload. Values and even counts stay local.
            return {"status": "local_view"}, ("private", name)
        if name in {"doctor_search", "hospital_search"}:
            prefs = Preferences(place=args.place, specialty=args.specialty, radius_km=args.radius_km,
                                kinds=("doctor",) if name == "doctor_search" else ("hospital", "clinic"), live=True)
            result = await search(prefs)
            return {"status": result["mode"], "count": len(result["listings"])}, ("directory", result)
        if IDENTIFIERS.search(args.query) or CONTROL.search(args.query):
            return {"status": "scope_restricted"}, None
        if name in {"terminology_lookup", "medication_information"}:
            result = await asyncio.to_thread(lookup, "laboratory" if name == "terminology_lookup" else "medication", args.query)
            if result is None:
                return {"status": "lookup_unavailable"}, ("terminology", [])
            return {"status": "local_lookup", "count": len(result["candidates"])}, ("terminology", [result])
        citations, mode = await aeducation(args.query, purpose=args.scope if name == "medical_knowledge" else purpose,
                                           published_after=args.published_after if name == "medical_knowledge" else None)
        # Existing source activation only grants local rendering.
        return {"status": mode, "count": len(citations)}, ("citations", (citations, mode))
    except (ValidationError, ValueError):
        return {"status": "invalid_arguments"}, None
