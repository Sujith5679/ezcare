import json
from typing import Literal

from fastapi import APIRouter, File, Request, Response, UploadFile
from pydantic import Field

from .. import config
from ..auth.session import require
from ..database import connect, identifier
from ..providers.chat import configured, conversation_model
from ..rag.retrieval import proof_path
from ..services.operations import audit, recovery_code
from ..services.workspace import confirmed, fail, notify, professional
from ..services.documents.ocr import executable
from .accounts import rate_limit
from .workspace import Confirm

router = APIRouter(prefix="/admin")
credentials = APIRouter(prefix="/workspace/professional")
FILE_TYPES = {"application/pdf": (".pdf", b"%PDF-"), "image/png": (".png", b"\x89PNG\r\n\x1a\n"),
              "image/jpeg": (".jpg", b"\xff\xd8\xff")}


class Decision(Confirm):
    revision: int = Field(ge=1)
    decision: Literal["verified", "rejected", "clarification"]
    note: str = Field(min_length=1, max_length=500)


class AccountState(Confirm):
    active: bool


def files(db, doctor):
    return [dict(row) for row in db.execute(
        "SELECT id,revision,label,mime,created FROM credential_documents WHERE doctor=? ORDER BY revision DESC,created DESC",
        (doctor,))]


def reviews(db, doctor):
    return [dict(row) for row in db.execute(
        "SELECT revision,decision,reference,reviewed FROM credential_reviews WHERE doctor=? ORDER BY revision DESC",
        (doctor,))]


@router.get("")
def overview(request: Request, q: str = "", state: Literal["all","pending","clarification","verified","rejected"] = "pending"):
    require(request, "admin")
    q = q.strip()[:80].lower()
    with connect() as db:
        metrics = {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                   for table in ("users", "care_requests", "booked_visits")}
        statuses = {row[0]: row[1] for row in db.execute("SELECT state,count(*) FROM care_requests GROUP BY state")}
        users = [dict(row) for row in db.execute("""SELECT id,name,email,role,active,demo FROM users
            WHERE instr(lower(name || ' ' || email),?)>0 OR ?='' ORDER BY name LIMIT 100""", (q,q))]
        candidates = [dict(row) for row in db.execute("""SELECT p.doctor,u.name,p.status,p.revision,p.specialty,u.active
            FROM professional_profiles p JOIN users u ON u.id=p.doctor WHERE p.registration<>''
            AND (?='all' OR p.status=?) ORDER BY p.revision DESC,u.name LIMIT 100""", (state,state))]
        log = [dict(row) for row in db.execute("""SELECT a.event,a.target,a.created,u.name
            FROM audit_events a LEFT JOIN users u ON u.id=a.actor ORDER BY a.id DESC LIMIT 100""")]
        visits = [dict(row) for row in db.execute("""SELECT v.id,v.status,s.starts,s.ends,s.mode FROM booked_visits v
            JOIN consultation_slots s ON s.id=v.slot ORDER BY s.starts DESC LIMIT 35""")]
    return {"metrics":metrics,"care_states":statuses,"accounts":users,"candidates":candidates,"activity":log,"visits":visits}


@router.get("/system")
def system(request: Request, verify: bool = False):
    actor = require(request, "admin")
    from scripts.setup_assets import verify as verify_assets

    manifest = config.KNOWLEDGE / config.ASSET_MANIFEST
    try:
        proof_path()
        evidence = "available"
    except (OSError, ValueError):
        evidence = "unavailable"
    integrity, checked = ("available" if manifest.is_file() else "missing"), 0
    if verify:
        rate_limit(f"assets:{actor.id}", 3, 60)
        try:
            checked = verify_assets(config.KNOWLEDGE)
            integrity = "verified"
        except (OSError, ValueError, TypeError, KeyError):
            integrity = "verification_failed"
    paddle = (config.DATA / "paddle-runtime/Scripts/python.exe").is_file() and (
        config.KNOWLEDGE / "local-data/pretraining-runtime/paddle-models").is_dir()
    selected = conversation_model()
    return {"provider":selected.provider,"model":selected.model_id,"configuration":configured() or "configured",
            "knowledge":integrity,"verified_files":checked,"retrieval":evidence,
            "tesseract":config.OCR.is_file() or executable() is not None,"paddle":paddle}


@router.get("/doctors/{doctor}")
def credential_review(doctor: str, request: Request):
    require(request, "admin")
    with connect() as db:
        row = professional(db, doctor)
        if row is None:
            fail(404, "Professional profile not found.")
        versions = [dict(row) for row in db.execute(
            "SELECT revision,snapshot,created FROM credential_submissions WHERE doctor=? ORDER BY revision DESC LIMIT 25", (doctor,))]
        for version in versions:
            version["snapshot"] = json.loads(version["snapshot"])
        return {"profile": dict(row), "documents":files(db,doctor), "reviews":reviews(db,doctor), "versions":versions}


@router.put("/doctors/{doctor}/review", status_code=204)
def decide(doctor: str, payload: Decision, request: Request):
    actor = require(request, "admin")
    confirmed(payload.confirmed)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = professional(db, doctor)
        if not row or row["demo"] or not row["registration"] or not row["active"]:
            fail(404, "Active professional submission not found.")
        if row["revision"] != payload.revision or row["status"] != "pending":
            fail(409, "The submission changed or was already reviewed.")
        if payload.decision == "verified" and not db.execute(
            "SELECT 1 FROM credential_documents WHERE doctor=? AND revision=?", (doctor,payload.revision)
        ).fetchone():
            fail(422, "Review an uploaded credential document for this revision before approval.")
        db.execute("INSERT INTO credential_reviews(doctor,revision,decision,reference,reviewer) VALUES(?,?,?,?,?)",
                   (doctor,payload.revision,payload.decision,payload.note,actor.id))
        db.execute("UPDATE professional_profiles SET status=?,review_note=? WHERE doctor=?",
                   (payload.decision,payload.note,doctor))
        audit(db,actor.id,"credential_" + payload.decision,doctor)
        notify(db,doctor,"A local reviewer recorded a decision on your professional submission.","professional")


@router.put("/accounts/{user}/state", status_code=204)
def account_state(user: str, payload: AccountState, request: Request):
    actor = require(request, "admin")
    confirmed(payload.confirmed)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT role,active FROM users WHERE id=?", (user,)).fetchone()
        if not row or row["role"] == "admin":
            fail(404, "Manage administrator accounts from the workstation console.")
        if bool(row["active"]) == payload.active:
            return
        db.execute("UPDATE users SET active=? WHERE id=?", (payload.active,user))
        if not payload.active:
            db.execute("DELETE FROM sessions WHERE user_id=?", (user,))
            db.execute("DELETE FROM recovery_codes WHERE user_id=?", (user,))
        audit(db,actor.id,"account_enabled" if payload.active else "account_suspended",user)


@router.post("/accounts/{user}/recovery")
def issue_recovery(user: str, payload: Confirm, request: Request):
    actor = require(request, "admin")
    confirmed(payload.confirmed)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM users WHERE id=? AND role<>'admin' AND active=1 AND demo=0", (user,)).fetchone():
            fail(404,"Active regular account not found.")
        code = recovery_code(db,user)
        audit(db,actor.id,"recovery_issued",user)
    return {"code":code}


@credentials.get("/submission")
def submission(request: Request):
    actor = require(request, "doctor")
    with connect() as db:
        return {"documents":files(db,actor.id),"reviews":reviews(db,actor.id)}


@credentials.post("/{revision}/documents", status_code=201)
async def attach(revision: int, request: Request, file: UploadFile = File(...)):
    return await attach_evidence(revision, request, file)


async def attach_evidence(revision, request, file, *, receipt=None):
    actor = require(request, "doctor")
    body = await file.read(2_000_001)
    file_type = FILE_TYPES.get(file.content_type or "")
    if not 1 <= len(body) <= 2_000_000 or not file_type or not body.startswith(file_type[1]):
        fail(422, "Choose a PDF, PNG or JPEG credential document under 2 MB.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = professional(db, actor.id)
        live = db.execute("SELECT 1 FROM sessions WHERE id=? AND expires>unixepoch()", (actor.session,)).fetchone()
        if not live or not row or row["revision"] != revision or row["status"] != "pending" or not row["registration"]:
            fail(409, "Save your professional details and attach evidence to the current pending revision.")
        if receipt:
            previous = db.execute("""SELECT d.id FROM chat_attachment_files f JOIN credential_documents d ON d.id=f.report
                WHERE f.session=? AND f.batch=? AND f.position=? AND d.doctor=? AND d.revision=?""",
                (actor.session, *receipt, actor.id, revision)).fetchone()
            if previous:
                return {"id": previous["id"]}
        if db.execute("SELECT count(*) FROM credential_documents WHERE doctor=? AND revision=?", (actor.id,revision)).fetchone()[0] >= 4:
            fail(409, "Only four files can be attached to a revision.")
        key = identifier()
        db.execute("INSERT INTO credential_documents(id,doctor,revision,label,mime,body) VALUES(?,?,?,?,?,?)",
                   (key,actor.id,revision,"Credential evidence" + file_type[0],file.content_type,body))
        if receipt:
            db.execute("INSERT INTO chat_attachment_files(session,batch,position,report) VALUES(?,?,?,?)",
                       (actor.session, *receipt, key))
        audit(db,actor.id,"credential_document_attached",actor.id)
    return {"id":key}


@credentials.get("/documents/{document}")
@router.get("/documents/{document}")
def credential_file(document: str, request: Request):
    actor = require(request)
    with connect() as db:
        row = db.execute("SELECT doctor,mime,body FROM credential_documents WHERE id=?", (document,)).fetchone()
        if not row or (actor.role != "admin" and (actor.role != "doctor" or row["doctor"] != actor.id)):
            fail(404, "Credential file not found.")
        if actor.role == "admin":
            audit(db,actor.id,"credential_document_opened",row["doctor"])
    return Response(row["body"], media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="credential{FILE_TYPES[row["mime"]][0]}"'})
