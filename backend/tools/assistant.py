import asyncio
import json
from datetime import UTC, datetime
from typing import Literal
from unicodedata import category

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ..api.accounts import rate_limit
from ..api.reports import details, extract_upload, summaries
from ..database import connect
from ..rag.retrieval import aeducation
from ..services.discovery.contracts import PLACES, SPECIALTIES, Preferences
from ..services.discovery.search import search
from ..services.terminology import lookup
from ..services.privacy import sensitive
from ..services.record_access import consultation_stamp, report_stamp, stamp
from ..services.workspace import subject, visits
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
    query: str | None = Field(default=None, min_length=1, max_length=80, description="Name or address terms")

    @field_validator("query")
    @classmethod
    def validate_query_characters(cls, query):
        if query and any(category(char)[0] not in "LMN" and char not in " .,&'-" for char in query):
            raise ValueError("Enter only public name or address terms.")
        return query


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


def active_profile(db, actor, profile):
    if not db.execute("SELECT 1 FROM sessions WHERE id=? AND user_id=? AND expires>unixepoch()",
                      (actor.session, actor.id)).fetchone():
        return None
    try:
        return subject(db, actor, profile)
    except HTTPException:
        return None


UNAVAILABLE = "This profile is unavailable or its owner has not enabled local record sharing."


def private(name, actor, profile=None):
    if name == "doctor_matches":
        from ..api.matching import find_matches

        with connect() as db:
            selected = active_profile(db,actor,profile) if actor.role == "patient" else None
            matches = find_matches(db,actor,selected["preferred_doctor"] if selected else None)
        return {"label":"Registered EzCare doctors","action":"discovery?view=registered",
                "items":[{"title":row["name"],"note":" · ".join([row["specialty"],*row["reasons"]])} for row in matches[:6]]}
    if actor.role == "guest" and name == "health_tracking":
        with connect() as db:
            rows = db.execute("SELECT kind AS title,value||' '||unit AS note FROM guest_measurements "
                              "WHERE session=? ORDER BY observed DESC LIMIT 8", (actor.session,)).fetchall()
        return {"label": "Temporary measurements", "action": "tracking", "items": [dict(row) for row in rows]}
    if actor.role == "guest" and name == "medical_reports":
        with connect() as db:
            db.execute("BEGIN")
            row = db.execute("SELECT * FROM guest_reports WHERE session=? AND expires>unixepoch() ORDER BY expires DESC LIMIT 1",
                             (actor.session,)).fetchone()
            if row:
                report_stamp(db, row["id"], guest=True)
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
            if actor.role == "patient":
                active = active_profile(db, actor, profile)
                if active is None:
                    return {"label": "Appointments", "notice": UNAVAILABLE}
                allowed = {row["id"] for row in db.execute("SELECT id FROM care_requests WHERE profile=?",
                                                           (active["id"],))}
                rows = [row for row in rows if row["care"] in allowed]
        return {"label": "Your in-app appointments", "action": "appointments", "items": [
            {"title": row["patient"] if actor.role == "doctor" else row["doctor"],
             "note": f'{datetime.fromtimestamp(row["starts"], UTC):%Y-%m-%d %H:%M UTC} · {row["status"]}'}
            for row in rows[:8]]}
    if actor.role == "doctor" and name == "clinical_summaries":
        with connect() as db:
            db.execute("BEGIN")
            rows = db.execute("""SELECT d.kind,d.state,d.revision,c.id AS care,c.doctor,p.owner FROM clinical_drafts d
                JOIN care_requests c ON d.care=c.id AND c.state='accepted'
                JOIN health_profiles p ON p.id=c.profile
                JOIN consents s ON s.patient=p.owner AND s.scope='records' AND s.grantee='self' AND s.granted=1
                JOIN professional_profiles physician ON physician.doctor=c.doctor AND physician.status IN ('verified','demo')
                WHERE c.doctor=? AND d.doctor_visible=1 ORDER BY d.created DESC LIMIT 15""", (actor.id,)).fetchall()
            for row in rows:
                stamp(db, "care", row["care"])
                consultation_stamp(db, row)
        return {"label": "Your clinical draft queue", "action": "clinical-drafts", "items": [
            {"title": row["kind"].replace("_", " ").capitalize(), "note": f'{row["state"]} · version {row["revision"]}'}
            for row in rows]}
    if not actor.id or actor.role != "patient":
        return {"label": "Your records", "notice": "Sign in with a patient account to see local records."}
    with connect() as db:
        db.execute("BEGIN")
        active = active_profile(db, actor, profile)
        if active is None:
            return {"label": "Your records", "notice": UNAVAILABLE}
        key = active["id"]
        if name == "longitudinal_history":
            from ..services.timeline import timeline
            from ..services.workspace import SCOPES

            items = timeline(db,active,SCOPES,own_notes=active["owner"]==actor.id)
            return {"label":"Selected profile timeline","action":"timeline","items":[
                {"title":item["title"],"note":f'{item["origin"].replace("_"," ")} · {item["text"]}'} for item in items[:10]]}
        if name == "followup_tasks" and active["owner"] == actor.id:
            rows = db.execute("SELECT title,kind,outcome FROM care_tasks WHERE profile=? ORDER BY due LIMIT 10",(key,))
            return {"label":"Care tasks and follow-ups","action":"care-plans","items":[
                {"title":row["title"],"note":row["outcome"] or "Scheduled"} for row in rows]}
        if name == "patient_profile":
            return {"label": "Selected health profile", "items": [{"title": active["name"],
                    "note": active["allergies"] or "No allergies recorded."}]}
        if name in {"health_tracking", "symptom_intake"}:
            tracking = name == "health_tracking"
            query = ("SELECT kind AS title,value||' '||unit AS note FROM tracked_health WHERE profile=? ORDER BY observed DESC"
                     if tracking else "SELECT duration AS title,description AS note FROM symptom_intakes WHERE profile=? ORDER BY created DESC")
            return {"label": "Your measurements" if tracking else "Your symptom intake",
                    "action": "tracking" if tracking else "symptoms",
                    "items": [dict(row) for row in db.execute(query + " LIMIT 8", (key,))]}
        if name == "medical_reports":
            reports = summaries(db, key, saved=True)
            items = []
            for report in reports[:3]:
                report_stamp(db, report["id"])
                row = db.execute("SELECT * FROM reports WHERE id=? AND coalesce(profile,patient)=? AND saved=1",
                                 (report["id"], key)).fetchone()
                if not row:
                    continue
                item = details(row)
                view = {"id": item["id"], "title": item["label"], "findings": item["findings"][:8],
                        "corrections": item["corrections"]}
                items.append(view)
            return {"label": "Your reports", "items": items}
        kinds = ("medication",) if name == "patient_medications" else ("history", "followup", "appointment")
        rows = db.execute("SELECT kind,payload FROM records WHERE coalesce(profile,patient)=? "
                          "ORDER BY rowid DESC LIMIT 24", (key,)).fetchall()
        return {"label": "Your medications" if name == "patient_medications" else "Your medical history",
                "items": [json.loads(row["payload"]) for row in rows if row["kind"] in kinds][:8]}


async def private_result(name, actor, profile=None):
    if name != "report_ocr":
        return private(name, actor, profile)
    if actor.role == "guest":
        return private("medical_reports", actor)
    label = "Report transcription"
    if not actor.id or actor.role != "patient":
        return {"label": label, "notice": "Sign in with a patient account to use local OCR."}
    with connect() as db:
        db.execute("BEGIN")
        active = active_profile(db, actor, profile)
        if active is None:
            return {"label": label, "notice": UNAVAILABLE}
        key = active["id"]
        row = db.execute("""
            SELECT r.id,r.label,f.mime,f.body FROM reports r JOIN report_files f ON f.report=r.id
            WHERE coalesce(r.profile,r.patient)=? AND (r.saved=1 OR r.created>unixepoch()-86400)
            ORDER BY r.created DESC,r.rowid DESC LIMIT 1
        """, (key,)).fetchone()
        if row:
            report_stamp(db, row["id"])
    if not row:
        return {"label": label, "notice": "Upload a fictional report to run local OCR."}
    try:
        rate_limit(f"ocr_tool:{actor.id}", 4, 60)
        extracted = await extract_upload(row["body"], row["mime"])
    except (TimeoutError, OSError, ValueError, RuntimeError, ArithmeticError):
        return {"label": label, "notice": "Local extraction was unavailable. Check the file or open it from Reports."}
    with connect() as db:
        if active_profile(db, actor, key) is None or not db.execute(
            "SELECT 1 FROM reports WHERE id=? AND coalesce(profile,patient)=? AND (saved=1 OR created>unixepoch()-86400)",
            (row["id"], key),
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
        if getattr(args, "query", None) and sensitive(args.query):
            return {"status": "scope_restricted"}, None
        if name in {"doctor_search", "hospital_search"}:
            prefs = Preferences(place=args.place, specialty=args.specialty, radius_km=args.radius_km, directory_query=args.query,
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
