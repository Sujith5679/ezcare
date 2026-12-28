import json
import re
import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, StringConstraints

from .. import config
from ..auth.session import require
from ..database import connect, consent, identifier
from ..services.documents import analysis, pipeline
from ..services.documents.contracts import Extraction
from .accounts import rate_limit

router = APIRouter(prefix="/reports")
LIMIT = 4 * 1024**2
ACCEPT = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": ".jpg"}
CORRECTION_KEY = re.compile(r"^(\d{1,2})\.(test_name|value|unit|reference_range|report_flag)$")


def permitted(db, patient):
    if not consent(db, patient, "records"):
        raise HTTPException(403, "Enable local record storage consent in your dashboard.")


def find(db, patient, report):
    row = db.execute(
        "SELECT * FROM reports WHERE id=? AND patient=? AND (saved=1 OR created>unixepoch()-86400)",
        (report, patient),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Report not found.")
    return row


def summaries(db, patient, *, saved=False):
    return [dict(row) for row in db.execute(
        "SELECT id,label,saved,created FROM reports WHERE patient=? AND "
        "(saved=1 OR (saved=? AND created>unixepoch()-86400)) ORDER BY created DESC,id",
        (patient, int(saved)),
    )]


def details(row):
    return {"id": row["id"], "label": row["label"], "saved": bool(row["saved"]),
            **json.loads(row["extraction"]), "corrections": json.loads(row["corrections"])}


def render(extraction: Extraction):
    findings, _, _, _ = analysis.fields(extraction)
    return {
        "sha256": extraction.sha256,
        "pages": [page.model_dump(mode="json") for page in extraction.pages],
        "findings": [finding.model_dump(mode="json") for finding in findings[:100]],
    }


async def extract_upload(body, mime):
    with tempfile.TemporaryDirectory(prefix="ocr-", dir=config.UPLOADS) as temp:
        source = Path(temp) / ("source" + ACCEPT[mime])
        source.write_bytes(body)
        return render(await pipeline.extract(source, mime))


@router.get("")
def reports(request: Request):
    actor = require(request, "patient")
    with connect() as db:
        permitted(db, actor.id)
        return summaries(db, actor.id)


@router.post("", status_code=201)
async def upload(request: Request, file: Annotated[UploadFile, File()]):
    actor = require(request, "patient")
    rate_limit(f"reports:{actor.id}", 6, 60)
    with connect() as db:
        permitted(db, actor.id)
    try:
        body = await file.read(LIMIT + 1)
        mime = file.content_type
        label = re.sub(r"[\x00-\x1f\x7f]", "", (file.filename or "Report").replace("\\", "/").rsplit("/", 1)[-1])[:120]
    finally:
        await file.close()
    if mime not in ACCEPT or not body:
        raise HTTPException(415, "Select a PDF, PNG or JPEG file.")
    if len(body) > LIMIT:
        raise HTTPException(413, "The file exceeds 4 MiB.")
    try:
        extracted = await extract_upload(body, mime)
    except (TimeoutError, ValueError, OSError, RuntimeError, ArithmeticError):
        raise HTTPException(422, "Extraction failed. Use a clear printed PDF or image within the page limits and check OCR installation.") from None
    if not any(line["text"].strip() for page in extracted["pages"] for line in page["lines"]):
        raise HTTPException(422, "No readable text was extracted. Try a clearer printed copy.")
    if await request.is_disconnected():
        raise HTTPException(499, "Upload was cancelled.")
    report = identifier()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        permitted(db, actor.id)
        if not db.execute("SELECT 1 FROM sessions WHERE id=? AND user_id=? AND expires>unixepoch()",
                          (actor.session, actor.id)).fetchone():
            raise HTTPException(401, "Sign in to continue.")
        db.execute("DELETE FROM reports WHERE patient=? AND saved=0 AND created<=unixepoch()-86400", (actor.id,))
        if db.execute("SELECT count(*) FROM reports WHERE patient=?", (actor.id,)).fetchone()[0] >= 20:
            raise HTTPException(409, "Delete an existing report before uploading another.")
        db.execute("INSERT INTO reports(id,patient,label,extraction) VALUES(?,?,?,?)",
                   (report, actor.id, label or "Report", json.dumps(extracted)))
        db.execute("INSERT INTO report_files VALUES(?,?,?)", (report, mime, body))
        return details(find(db, actor.id, report))


@router.get("/{report}")
def get_report(report: str, request: Request):
    actor = require(request, "patient")
    with connect() as db:
        permitted(db, actor.id)
        return details(find(db, actor.id, report))


@router.get("/{report}/original")
def original(report: str, request: Request):
    actor = require(request, "patient")
    with connect() as db:
        permitted(db, actor.id)
        find(db, actor.id, report)
        row = db.execute("SELECT mime,body FROM report_files WHERE report=?", (report,)).fetchone()
        if not row:
            raise HTTPException(404, "Original file unavailable.")
    return Response(row["body"], media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="report{ACCEPT[row["mime"]]}"'})


Correction = Annotated[str, StringConstraints(max_length=180, strip_whitespace=True)]


class Review(BaseModel):
    corrections: dict[str, Correction] = Field(default_factory=dict, max_length=500)
    confirmed: bool


@router.put("/{report}")
def review(payload: Review, report: str, request: Request):
    actor = require(request, "patient")
    if not payload.confirmed:
        raise HTTPException(422, "Confirm the transcription review before saving.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        permitted(db, actor.id)
        row = find(db, actor.id, report)
        number = len(json.loads(row["extraction"])["findings"])
        for key in payload.corrections:
            match = CORRECTION_KEY.fullmatch(key)
            if not match or int(match[1]) >= number:
                raise HTTPException(422, "A correction refers to an unknown field.")
        db.execute("UPDATE reports SET corrections=?,saved=1 WHERE id=? AND patient=?",
                   (json.dumps(payload.corrections), report, actor.id))
        return details(find(db, actor.id, report))


@router.delete("/{report}", status_code=204)
def delete_report(report: str, request: Request):
    actor = require(request, "patient")
    with connect() as db:
        if not db.execute("DELETE FROM reports WHERE id=? AND patient=?", (report, actor.id)).rowcount:
            raise HTTPException(404, "Report not found.")
