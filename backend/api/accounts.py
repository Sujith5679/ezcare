import json
import sqlite3
from collections import defaultdict
from threading import Lock
from time import monotonic
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from .. import config
from ..auth.demo import DOCTOR, PATIENT
from ..auth.session import COOKIE, DUMMY, EMAIL, get_actor, is_loopback, new_session, password_hash, remove, require, token_hash, verify_password
from ..database import connect, consent, identifier, record_summary
from ..services.workspace import clear_profile_context, now, summary, visits
from ..services.operations import audit, recovery_code

router = APIRouter()
attempts = defaultdict(list)
limiter_lock = Lock()


def rate_limit(key, limit, seconds):
    now = monotonic()
    with limiter_lock:
        if len(attempts) >= 2048:
            for old in list(attempts):
                attempts[old] = [attempt for attempt in attempts[old] if now - attempt[0] < attempt[1]]
                if not attempts[old]:
                    del attempts[old]
            if len(attempts) >= 2048 and key not in attempts:
                raise HTTPException(429, "The local request limit was reached.")
        history = [attempt for attempt in attempts[key] if now - attempt[0] < attempt[1]]
        if len(history) >= limit:
            raise HTTPException(429, "Too many requests. Wait and try again.")
        attempts[key] = [*history, (now, seconds)]


class Login(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=False, extra="forbid")
    email: str = Field(min_length=4, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class Signup(Login):
    name: str = Field(min_length=1, max_length=70)
    role: Literal["patient", "doctor"] = "patient"
    transfer_guest: bool = False


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=70, pattern=r"^\s*\S")


class Consent(BaseModel):
    granted: bool


class ChangePassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current: str = Field(min_length=1, max_length=128)
    replacement: str = Field(min_length=12, max_length=128)


class Recovery(BaseModel):
    email: str = Field(min_length=4, max_length=254)
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{32}$")
    password: str = Field(min_length=12, max_length=128)


def transfer_guest(db, previous, user):
    if not previous or previous.role != "guest" or not db.execute(
        "SELECT 1 FROM sessions WHERE id=? AND user_id IS NULL AND expires>unixepoch()", (previous.session,)
    ).fetchone():
        raise HTTPException(409, "The guest session ended. Register without transferring temporary data.")
    db.execute("INSERT INTO consents(patient,scope,grantee,granted) VALUES(?,'records','self',1)", (user,))
    for row in db.execute("SELECT * FROM guest_measurements WHERE session=?", (previous.session,)):
        db.execute("INSERT INTO tracked_health VALUES(?,?,?,?,?,?,?,?)",
                   (identifier(),user,user,row["kind"],row["value"],row["unit"],row["observed"],row["note"]))
    for row in db.execute("SELECT * FROM guest_reports WHERE session=? AND expires>unixepoch()", (previous.session,)):
        report = identifier()
        extraction = json.loads(row["extraction"])
        corrections = extraction.pop("corrections", None)
        db.execute("INSERT INTO reports(id,patient,profile,label,extraction,corrections,saved) VALUES(?,?,?,?,?,?,?)",
                   (report,user,user,row["label"],json.dumps(extraction),json.dumps(corrections or {}),int(corrections is not None)))
        db.execute("INSERT INTO report_files VALUES(?,?,?)", (report,row["mime"],row["body"]))
    note = db.execute("""SELECT json_extract(m.metadata,'$._context.symptoms') AS state,c.updated
        FROM conversations c JOIN messages m ON m.conversation=c.id
        WHERE c.owner=? AND json_type(m.metadata,'$._context.symptoms')='object' ORDER BY m.id DESC LIMIT 1""",
                      (previous.owner,)).fetchone()
    if note:
        state = json.loads(note["state"])
        observed = [str(state[field])[:60] for field in ("family", "duration", "temperature") if state.get(field)]
        if state.get("night"):
            observed.append("at night")
        if state.get("fatigue"):
            observed.append("tiredness")
        if observed:
            observed_at = state.get("observed_at", note["updated"])
            db.execute("""INSERT INTO memory_notes(id,profile,actor,body,created,updated,category,state)
                VALUES(?,?,?,?,?,?,'symptom','unconfirmed')""",
                       (identifier(), user, user, "Patient-reported guest symptom details: " + ", ".join(observed),
                        observed_at, observed_at))
    remove(db, previous)
    audit(db,user,"guest_data_transferred",user)


@router.get("/session")
def session(request: Request):
    actor = get_actor(request)
    return {
        "authenticated": bool(actor and actor.id),
        "role": actor.role if actor else "guest",
        "name": actor.name if actor else "Guest",
        "email": actor.email if actor else None,
        "demo": bool(actor and actor.demo),
    }


@router.post("/guest", status_code=204)
def guest(request: Request, response: Response):
    if get_actor(request) is None:
        rate_limit("guest", 60, 60)
        new_session(request, response)


@router.post("/register", status_code=201)
def register(payload: Signup, request: Request, response: Response):
    rate_limit("register", 12, 60)
    email = payload.email.strip().lower()
    if not EMAIL.fullmatch(email) or email in {PATIENT, DOCTOR, *config.ALL_LOCAL_ACCOUNTS, *config.DEMO_ACCOUNTS}:
        raise HTTPException(422, "Enter a valid email address available for registration.")
    if len(payload.password) < 12 or not payload.name.strip():
        raise HTTPException(422, "Enter your display name and a password of at least 12 characters.")
    if payload.transfer_guest and payload.role != "patient":
        raise HTTPException(422, "Guest health data can only be transferred to a patient account.")
    previous = get_actor(request) if payload.transfer_guest else None
    user = identifier()
    hashed = password_hash(payload.password)
    try:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO users(id,email,password,role,name) VALUES(?,?,?,?,?)",
                       (user, email, hashed, payload.role, payload.name.strip()))
            if payload.role == "patient":
                db.execute("INSERT INTO health_profiles(id,owner,name,relationship) VALUES(?,?,?,'self')",
                           (user, user, payload.name.strip()))
            else:
                db.execute("INSERT INTO professional_profiles(doctor) VALUES(?)", (user,))
            if payload.transfer_guest:
                transfer_guest(db, previous, user)
            audit(db,user,"account_registered",user)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "That account could not be registered.") from None
    new_session(request, response, user)
    return {"role": payload.role}


@router.get("/guest-transfer")
def guest_transfer_available(request: Request):
    actor = get_actor(request)
    if not actor or actor.role != "guest":
        return {"available":False}
    with connect() as db:
        return {"available": bool(db.execute("""SELECT 1 FROM guest_measurements WHERE session=?
            UNION ALL SELECT 1 FROM guest_reports WHERE session=? AND expires>unixepoch()
            UNION ALL SELECT 1 FROM conversations c JOIN messages m ON m.conversation=c.id
              WHERE c.owner=? AND json_type(m.metadata,'$._context.symptoms')='object' LIMIT 1""",
            (actor.session,actor.session,actor.owner)).fetchone())}


@router.post("/login", status_code=204)
def login(payload: Login, request: Request, response: Response):
    rate_limit("login", 20, 60)
    with connect() as db:
        row = db.execute("SELECT id,password,role,active FROM users WHERE email=?", (payload.email.strip().lower(),)).fetchone()
    if (not verify_password(payload.password, row["password"] if row else DUMMY)
            or not row or not row["active"] or (row["role"] == "admin" and not is_loopback(request))
            or not config.uses_local_account(request, payload.email.strip().lower())):
        raise HTTPException(401, "Email or password is incorrect.")
    new_session(request, response, row["id"], verified_password=row["password"])


@router.post("/recovery", status_code=204)
def recover(payload: Recovery, request: Request):
    rate_limit("recovery", 12, 60)
    if not is_loopback(request):
        raise HTTPException(403, "Account recovery is available at the local workstation.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT u.id FROM users u JOIN recovery_codes r ON r.user_id=u.id
            WHERE u.email=? AND u.active=1 AND u.demo=0 AND u.role<>'admin' AND r.token_hash=? AND r.expires>unixepoch()""",
            (payload.email.strip().lower(), token_hash(payload.code))).fetchone()
        if not row:
            raise HTTPException(401, "The recovery code is invalid or expired.")
        db.execute("UPDATE users SET password=? WHERE id=?", (password_hash(payload.password),row["id"]))
        db.execute("DELETE FROM recovery_codes WHERE user_id=?", (row["id"],))
        db.execute("DELETE FROM sessions WHERE user_id=?", (row["id"],))
        audit(db,row["id"],"account_recovered",row["id"])


@router.post("/recovery/code")
def own_recovery(payload: Login, request: Request):
    actor = require(request)
    rate_limit(f"recovery-code:{actor.id}", 4, 60)
    if actor.demo or actor.role == "admin" or payload.email.strip().lower() != actor.email:
        raise HTTPException(403, "Use your regular local account to generate a recovery code.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("SELECT password FROM users WHERE id=? AND active=1", (actor.id,)).fetchone()
        if not current or not verify_password(payload.password, current["password"]):
            raise HTTPException(403, "Current password is incorrect.")
        code = recovery_code(db, actor.id)
        audit(db,actor.id,"recovery_issued",actor.id)
    return {"code":code}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    actor = get_actor(request)
    if actor:
        with connect() as db:
            remove(db, actor)
    response.delete_cookie(COOKIE, samesite="strict", httponly=True)


@router.patch("/profile", status_code=204)
def profile(payload: Profile, request: Request):
    actor = require(request)
    with connect() as db:
        db.execute("UPDATE users SET name=? WHERE id=?", (payload.name.strip(), actor.id))
        if actor.role == "patient":
            db.execute("UPDATE health_profiles SET name=? WHERE id=? AND owner=?",
                       (payload.name.strip(), actor.id, actor.id))


@router.put("/password", status_code=204)
def change_password(payload: ChangePassword, request: Request, response: Response):
    actor = require(request)
    if actor.demo:
        raise HTTPException(403, "Sample account passwords are managed by the workstation owner.")
    rate_limit(f"password:{actor.id}", 6, 60)
    if payload.current == payload.replacement:
        raise HTTPException(422, "Choose a different password.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("SELECT password FROM users WHERE id=?", (actor.id,)).fetchone()
        if not current or not verify_password(payload.current, current["password"]):
            raise HTTPException(403, "The current password is incorrect.")
        replacement = password_hash(payload.replacement)
        db.execute("UPDATE users SET password=? WHERE id=?", (replacement, actor.id))
        db.execute("DELETE FROM sessions WHERE user_id=?", (actor.id,))
        db.execute("DELETE FROM recovery_codes WHERE user_id=?", (actor.id,))
        audit(db,actor.id,"password_changed",actor.id)
    new_session(request, response, actor.id, verified_password=replacement)


@router.get("/dashboard")
def dashboard(request: Request):
    actor = require(request)
    if actor.role == "admin":
        raise HTTPException(403, "Open the administration dashboard.")
    with connect() as db:
        current_time = now()
        schedule = [row for row in reversed(visits(db, actor))
                    if row["status"] == "booked" and row["starts"] >= current_time]
        common = {"upcoming": schedule[:4], "unread": db.execute(
            "SELECT count(*) FROM notifications WHERE recipient=? AND read=0", (actor.id,),
        ).fetchone()[0], "notifications": [dict(row) for row in db.execute(
            "SELECT id,body,created,read FROM notifications WHERE recipient=? ORDER BY created DESC,rowid DESC LIMIT 3",
            (actor.id,),
        )]}
        if actor.role == "patient":
            allowed = consent(db, actor.id, "records")
            reports = db.execute(
                "SELECT id,label FROM reports WHERE coalesce(profile,patient)=? AND saved=1 ORDER BY created DESC,id", (actor.id,)
            ).fetchall() if allowed else []
            readings = [dict(row) for row in db.execute("""
                SELECT kind,value,unit,observed FROM (
                    SELECT kind,value,unit,observed,
                           row_number() OVER (PARTITION BY kind ORDER BY observed DESC,rowid DESC) AS rank
                    FROM tracked_health WHERE profile=?
                ) WHERE rank=1 ORDER BY observed DESC LIMIT 12
            """, (actor.id,))] if allowed else []
            tasks = [dict(row) for row in db.execute("""
                SELECT id,title,due FROM (
                    SELECT id,title,due FROM reminders WHERE profile=? AND completed=0
                    UNION ALL
                    SELECT id,title,due FROM care_tasks WHERE profile=? AND outcome IS NULL
                ) ORDER BY due,id LIMIT 4
            """, (actor.id, actor.id))] if allowed else []
            recent_followup = db.execute("""SELECT title,reported FROM care_tasks
                WHERE profile=? AND kind='follow_up' AND reported IS NOT NULL ORDER BY reported DESC LIMIT 1""",
                (actor.id,)).fetchone() if allowed else None
            return {**common, "consent": allowed, "records": record_summary(db, actor.id) if allowed else {},
                    "report_count": len(reports), "reports": [dict(row) for row in reports[:3]],
                    "latest_measurement": readings[0] if readings else None, "measurements": readings,
                    "tasks": tasks, "recent_followup": dict(recent_followup) if recent_followup else None}
        patients = db.execute("""
            SELECT p.*,u.demo,c.scopes,c.id AS care,
                   (SELECT count(*) FROM clinical_drafts a WHERE a.care=c.id
                    AND a.state='draft' AND a.doctor_visible=1) AS pending_drafts
            FROM care_requests c
            JOIN health_profiles p ON p.id=c.profile JOIN users u ON u.id=p.owner
            JOIN professional_profiles d ON d.doctor=c.doctor
            JOIN consents g ON g.patient=p.owner AND g.scope='records' AND g.grantee='self' AND g.granted=1
            WHERE c.doctor=? AND c.state='accepted' AND u.active=1 AND d.status IN ('verified','demo') ORDER BY p.name
        """, (actor.id,))
        pending = db.execute("""SELECT count(*) FROM care_requests c JOIN health_profiles p ON p.id=c.profile
            JOIN users u ON u.id=p.owner AND u.active=1
            JOIN consents g ON g.patient=p.owner AND g.scope='records' AND g.grantee='self' AND g.granted=1
            WHERE c.doctor=? AND c.state='pending'""", (actor.id,)).fetchone()[0]
        return {**common, "pending_consultations": pending,
                "patients": [{"id": row["id"], "name": row["name"], "demo": row["demo"], "care": row["care"],
                              "pending_drafts": row["pending_drafts"],
                              "records": summary(db, row, set(json.loads(row["scopes"])) & {"history", "medication"})}
                             for row in patients],
                "pending_drafts": sum(row["pending_drafts"] for row in patients)}


@router.put("/consent/records", status_code=204)
def records_consent(payload: Consent, request: Request):
    actor = require(request, "patient")
    with connect() as db:
        db.execute(
            "INSERT INTO consents(patient,scope,grantee,granted) VALUES (?,'records','self',?) "
            "ON CONFLICT(patient,scope,grantee) DO UPDATE SET granted=excluded.granted,updated=unixepoch()",
            (actor.id, payload.granted),
        )
        if not payload.granted:
            clear_profile_context(db, owner=actor.id)
            db.execute("""UPDATE conversation_actions SET state='cancelled',grant_json='{}' WHERE state='ready'
                AND conversation IN (SELECT id FROM conversations WHERE owner=?)""",(actor.owner,))
            db.execute("DELETE FROM reports WHERE patient=? AND saved=0", (actor.id,))
            db.execute("UPDATE consents SET granted=0 WHERE patient=? AND scope='doctor'", (actor.id,))
            db.execute("""UPDATE booked_visits SET status='cancelled',updated=unixepoch() WHERE status='booked'
                AND care IN (SELECT c.id FROM care_requests c JOIN health_profiles p ON p.id=c.profile WHERE p.owner=?)
                AND slot IN (SELECT id FROM consultation_slots WHERE starts>unixepoch())""", (actor.id,))
            db.execute("""UPDATE care_requests SET state='revoked',scopes='[]' WHERE state IN ('pending','accepted','clarification')
                        AND profile IN (SELECT id FROM health_profiles WHERE owner=?)""", (actor.id,))
            db.execute("""UPDATE caregiver_grants SET active=0,updated=unixepoch()
                        WHERE profile IN (SELECT id FROM health_profiles WHERE owner=?)""", (actor.id,))
        audit(db,actor.id,"records_consent_granted" if payload.granted else "records_consent_revoked",actor.id)
