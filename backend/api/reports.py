import json
import re
import tempfile
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, StringConstraints

from .. import config
from ..auth.session import get_actor
from ..database import connect, consent, identifier
from ..services.documents import analysis, pipeline
from ..services.documents.contracts import Extraction
from ..services.documents.limits import PDF_SECONDS, UPLOAD_BYTES, UPLOAD_MIB, DocumentError, MESSAGES, document_type
from ..services.chat_progress import sink
from ..services.workspace import subject
from ..services.record_access import begin_read, report_stamp
from .accounts import rate_limit

router = APIRouter(prefix="/reports")
LIMIT = UPLOAD_BYTES
ACCEPT = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": ".jpg"}
CORRECTION_KEY = re.compile(r"^(\d{1,3})\.(test_name|value|unit|reference_range|report_flag)$")
DATE_KEY = re.compile(r"^date\.(\d{1,2})$")
PRESCRIPTION_KEY = re.compile(r"^rx\.(\d{1,2})\.(medicine|strength)$")
PRESCRIPTION_HEADING = re.compile(r"^\s*(?:(?:printed|medical)\s+)?(?:prescription(?:\s+form)?|rx|℞)\s*:?\s*$", re.I)
LABELLED_MEDICINE = re.compile(r"^\s*(?:medicine|medication|drug)\s*:\s*([^;]+)(?:;\s*strength\s*:\s*([^;]+))?", re.I)
PRINTED_MEDICINE = re.compile(
    r"^\s*(?:\d+[.)]\s*[-–]?\s*)?(?:tab(?:let)?\.?|cap(?:sule)?\.?|syrup)\s+"
    r"([^\W\d_][\w ()-]{1,65}?)\s+(\d{1,5}(?:[.,]\d{1,3})?\s*(?:mg|mcg|µg|g)(?:\s*/\s*\d{1,3}\s*mL)?)(?=\s|$|[,;])",
    re.I,
)


def permitted(db, patient):
    if not consent(db, patient, "records"):
        raise HTTPException(403, "Enable local record storage consent in your dashboard.")


def find(db, patient, report):
    row = db.execute(
        "SELECT * FROM reports WHERE id=? AND coalesce(profile,patient)=? AND (saved=1 OR created>unixepoch()-86400)",
        (report, patient),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Report not found.")
    return row


def summaries(db, patient, *, saved=False):
    return [dict(row) for row in db.execute(
        "SELECT id,label,saved,created FROM reports WHERE coalesce(profile,patient)=? AND "
        "(saved=1 OR (saved=? AND created>unixepoch()-86400)) ORDER BY created DESC,id",
        (patient, int(saved)),
    )]


def details(row):
    return {"id": row["id"], "label": row["label"], "saved": bool(row["saved"]), "created": row["created"],
            **json.loads(row["extraction"]), "corrections": json.loads(row["corrections"])}


def render(extraction: Extraction):
    findings, headings, dates, notes = analysis.fields(extraction)
    prescription_entries = []
    prescription = any(PRESCRIPTION_HEADING.fullmatch(line.text) for page in extraction.pages for line in page.lines)
    for page in extraction.pages:
        for line_number, line in enumerate(page.lines):
            labelled = LABELLED_MEDICINE.match(line.text)
            match = labelled or (PRINTED_MEDICINE.match(line.text) if prescription else None)
            if match and len(prescription_entries) < 25:
                entry = analysis.locate(page.number, line_number, line.text, *match.span(1))
                strength = analysis.locate(page.number, line_number, line.text, *match.span(2)) if match[2] else None
                scores = [word.confidence for word in line.words if word.confidence is not None]
                prescription_entries.append({"medicine": entry.model_dump(mode="json") if entry else None,
                    "strength": strength.model_dump(mode="json") if strength else None,
                    "requires_confirmation": not labelled or page.method != "embedded_pdf_text",
                    "engine_score": min(scores) if scores else None})
    return {
        "sha256": extraction.sha256,
        "pages": [page.model_dump(mode="json") for page in extraction.pages],
        "findings": [finding.model_dump(mode="json") for finding in findings[:500]],
        "review_limit": "More fields are present in the page transcription." if len(findings) > 500 else None,
        "dates": [date.model_dump(mode="json") for date in dates[:24]],
        "headings": [heading.model_dump(mode="json") for heading in headings[:24]],
        "notes": [note.model_dump(mode="json") for note in notes[:24]],
        "prescription_entries": prescription_entries,
    }


async def extract_upload(body, mime, language=None):
    with tempfile.TemporaryDirectory(prefix="ocr-", dir=config.UPLOADS) as temp:
        source = Path(temp) / ("source" + ACCEPT[mime])
        source.write_bytes(body)
        return render(await pipeline.extract(source, mime, language=language))


def report_actor(request):
    actor = get_actor(request)
    if not actor or actor.role not in {"guest", "patient"}:
        raise HTTPException(401, "Start a guest session or sign in with a patient account.")
    return actor


def guest_report(db, session, report, *, track_access=True):
    if track_access:
        begin_read(db)
    row = db.execute("SELECT * FROM guest_reports WHERE id=? AND session=? AND expires>unixepoch()",
                     (report, session)).fetchone()
    if not row:
        raise HTTPException(404, "Temporary report not found.")
    if track_access:
        report_stamp(db, report, guest=True)
    return row


def guest_details(row):
    extracted = json.loads(row["extraction"])
    return {"id": row["id"], "label": row["label"], "saved": False, "temporary": True,
            "expires": row["expires"], "reviewed": "corrections" in extracted, "corrections": {}, **extracted}


def own_report(db, actor, report, *, write=False, records=True, allow_expired=False):
    begin_read(db)
    owner = db.execute("""SELECT patient,profile FROM reports
                          WHERE id=? AND (? OR saved=1 OR created>unixepoch()-86400)""",
                       (report, allow_expired)).fetchone()
    if not owner:
        raise HTTPException(404, "Report not found.")
    subject(db, actor, owner["profile"] or owner["patient"], write=write, records=records)
    if records and not write and not allow_expired:
        report_stamp(db, report)
    row = db.execute("""SELECT * FROM reports WHERE id=? AND (? OR saved=1 OR created>unixepoch()-86400)""",
                     (report, allow_expired)).fetchone()
    if not row:
        raise HTTPException(404, "Report not found.")
    return row


@router.get("")
def reports(request: Request, profile: str | None = None):
    actor = report_actor(request)
    with connect() as db:
        if actor.role == "guest":
            return [dict(row) for row in db.execute("""SELECT id,label,0 AS saved,1 AS temporary
                FROM guest_reports WHERE session=? AND expires>unixepoch() ORDER BY expires DESC""", (actor.session,))]
        view = subject(db, actor, profile)
        return summaries(db, view["id"])


@router.post("", status_code=201)
async def upload(request: Request, file: Annotated[UploadFile, File()], profile: str | None = None,
                 language: Literal["en","hi","ta"] = "en",
                 batch: Annotated[str | None, Query(pattern=r"^[a-f0-9]{32}$")] = None):
    from .chat import attachment_progress, publish_document_progress, while_connected

    key = (report_actor(request).session, batch) if batch else None

    async def extract():
        if key is None:
            return await upload_report(request, file, profile, language)
        token = publish_document_progress(key, 1, 1)
        try:
            return await upload_report(request, file, profile, language)
        finally:
            sink.reset(token)
            attachment_progress.pop(key, None)

    return await while_connected(request, extract(), timeout=PDF_SECONDS + 10, upload_key=key)


async def read_document(file):
    body = await file.read(LIMIT + 1)
    mime = file.content_type
    label = re.sub(r"[\x00-\x1f\x7f]", "", (file.filename or "Document").replace("\\", "/").rsplit("/", 1)[-1])[:120]
    if len(body) > LIMIT:
        raise HTTPException(413, f"The file exceeds {UPLOAD_MIB} MiB.")
    detected = document_type(body)
    if not detected:
        raise HTTPException(415, "The file is empty or does not contain a valid PDF, PNG or JPEG header.")
    if mime in ACCEPT and mime != detected:
        raise HTTPException(415, "The browser's file type does not match the document. Export the original as PDF, PNG or JPEG.")
    return body, detected, label or "Document"


async def extract_document(body, mime, language):
    try:
        extracted = await extract_upload(body, mime, language if language in {"hi", "ta"} else None)
    except DocumentError as error:
        status = (503 if error.code in {"ocr_unavailable", "ocr_language", "worker_unavailable"} else
                  504 if error.code == "ocr_timeout" else 429 if error.code == "worker_busy" else 422)
        raise HTTPException(status, str(error)) from None
    except TimeoutError:
        raise HTTPException(504, MESSAGES["ocr_timeout"]) from None
    except OSError:
        raise HTTPException(503, MESSAGES["worker_unavailable"]) from None
    except (ValueError, RuntimeError, ArithmeticError):
        raise HTTPException(422, MESSAGES["invalid_output"]) from None
    if not any(line["text"].strip() for page in extracted["pages"] for line in page["lines"]):
        extracted["manual_review_needed"] = True
    return extracted


def attachment_report(db, actor, receipt, profile):
    if not receipt:
        return None
    row = db.execute("""SELECT b.invalidated,f.report FROM chat_attachment_batches b
        LEFT JOIN chat_attachment_files f ON f.session=b.session AND f.batch=b.id AND f.position=?
        WHERE b.session=? AND b.id=?""", (receipt[1], actor.session, receipt[0])).fetchone()
    if row is not None and row["invalidated"]:
        raise HTTPException(409, "A report in this batch was deleted. Start a new upload.")
    if row is None or row["report"] is None:
        return None
    if actor.role == "guest":
        return guest_details(guest_report(db, actor.session, row["report"]))
    view = subject(db, actor, profile, write=True)
    return details(find(db, view["id"], row["report"]))


async def upload_report(request, file, profile=None, language="en", *, receipt=None):
    actor = report_actor(request)
    rate_limit(f"reports:{actor.owner}", 6, 60)
    rate_limit("reports_global", 30, 60)
    with connect() as db:
        if actor.role == "patient":
            subject(db, actor, profile, write=True)
        existing = attachment_report(db, actor, receipt, profile)
    if existing is not None:
        await file.close()
        return existing
    try:
        body, mime, label = await read_document(file)
    finally:
        await file.close()
    extracted = await extract_document(body, mime, language)
    if await request.is_disconnected():
        raise HTTPException(499, "Upload was cancelled.")
    report = identifier()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM sessions WHERE id=? AND user_id IS ? AND expires>unixepoch()",
                          (actor.session, actor.id)).fetchone():
            raise HTTPException(401, "Sign in to continue.")
        existing = attachment_report(db, actor, receipt, profile)
        if existing is not None:
            return existing
        if receipt:
            db.execute("INSERT INTO chat_attachment_files(session,batch,position,report) VALUES(?,?,?,?)",
                       (actor.session, *receipt, report))
        if actor.role == "guest":
            db.execute("DELETE FROM guest_reports WHERE expires<=unixepoch()")
            if db.execute("SELECT count(*) FROM guest_reports WHERE session=?", (actor.session,)).fetchone()[0] >= 3:
                raise HTTPException(409, "Delete a temporary report before uploading another.")
            db.execute("INSERT INTO guest_reports VALUES(?,?,?,?,?,?,unixepoch()+3600)",
                       (report, actor.session, label or "Report", json.dumps(extracted), mime, body))
            return guest_details(guest_report(db, actor.session, report))
        view = subject(db, actor, profile, write=True)
        db.execute("DELETE FROM reports WHERE patient=? AND saved=0 AND created<=unixepoch()-86400", (view["owner"],))
        if db.execute("SELECT count(*) FROM reports WHERE patient=?", (view["owner"],)).fetchone()[0] >= 40:
            raise HTTPException(409, "Delete an existing report before uploading another.")
        db.execute("INSERT INTO reports(id,patient,label,extraction,profile) VALUES(?,?,?,?,?)",
                   (report, view["owner"], label or "Report", json.dumps(extracted), view["id"]))
        db.execute("INSERT INTO report_files VALUES(?,?,?)", (report, mime, body))
        return details(find(db, view["id"], report))


@router.get("/{report}")
def get_report(report: str, request: Request):
    actor = report_actor(request)
    with connect() as db:
        if actor.role == "guest":
            return guest_details(guest_report(db, actor.session, report))
        return details(own_report(db, actor, report))


@router.get("/{report}/original")
def original(report: str, request: Request):
    actor = report_actor(request)
    with connect() as db:
        if actor.role == "guest":
            row = guest_report(db, actor.session, report)
        else:
            own_report(db, actor, report)
            row = db.execute("SELECT mime,body FROM report_files WHERE report=?", (report,)).fetchone()
        if not row:
            raise HTTPException(404, "Original file unavailable.")
    return Response(row["body"], media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="report{ACCEPT[row["mime"]]}"'})


Correction = Annotated[str, StringConstraints(max_length=180, strip_whitespace=True)]


class Review(BaseModel):
    corrections: dict[str, Correction] = Field(default_factory=dict, max_length=500)
    manual_transcription: str | None = Field(default=None, max_length=2400)
    confirmed: bool


@router.put("/{report}")
def review(payload: Review, report: str, request: Request):
    actor = report_actor(request)
    if not payload.confirmed:
        raise HTTPException(422, "Confirm the transcription review before saving.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = (guest_report(db, actor.session, report, track_access=False) if actor.role == "guest"
               else own_report(db, actor, report, write=True))
        extracted = json.loads(row["extraction"])
        prior = extracted.get("corrections", {}) if actor.role=="guest" else json.loads(row["corrections"])
        manual=(payload.manual_transcription.strip() if payload.manual_transcription is not None
                else prior.get("manual_transcription",""))
        if extracted.get("manual_review_needed") and not manual:
            raise HTTPException(422,"Enter a manual transcription before marking this report reviewed.")
        number = len(extracted["findings"])
        for key in payload.corrections:
            match = CORRECTION_KEY.fullmatch(key)
            date = DATE_KEY.fullmatch(key)
            prescription = PRESCRIPTION_KEY.fullmatch(key)
            if ((match and int(match[1]) < number) or (date and int(date[1]) < len(extracted.get("dates", ())))
                    or (prescription and int(prescription[1]) < len(extracted.get("prescription_entries", ())))):
                continue
            raise HTTPException(422, "A correction refers to an unknown field.")
        corrections = dict(payload.corrections)
        if manual:
            corrections["manual_transcription"]=manual
        if actor.role == "guest":
            extracted["corrections"] = corrections
            db.execute("UPDATE guest_reports SET extraction=? WHERE id=? AND session=?",
                       (json.dumps(extracted), report, actor.session))
            return guest_details(guest_report(db, actor.session, report))
        db.execute("UPDATE reports SET corrections=?,saved=1 WHERE id=?", (json.dumps(corrections), report))
        return details(own_report(db, actor, report))


@router.delete("/{report}", status_code=204)
def delete_report(report: str, request: Request):
    actor = report_actor(request)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if actor.role == "guest":
            guest_report(db, actor.session, report)
            db.execute("DELETE FROM guest_reports WHERE id=? AND session=?", (report, actor.session))
        else:
            own_report(db, actor, report, write=True, records=False, allow_expired=True)
            db.execute("DELETE FROM reports WHERE id=?", (report,))
