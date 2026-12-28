import sqlite3
from collections import defaultdict
from threading import Lock
from time import monotonic
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from .. import config
from ..auth.demo import DOCTOR, PATIENT
from ..auth.session import COOKIE, DUMMY, EMAIL, get_actor, new_session, password_hash, remove, require, verify_password
from ..database import connect, consent, identifier, record_summary
from ..services.workspace import now, summary, visits
import json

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


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=70, pattern=r"^\s*\S")


class Consent(BaseModel):
    granted: bool


class ChangePassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current: str = Field(min_length=1, max_length=128)
    replacement: str = Field(min_length=12, max_length=128)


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
    if not EMAIL.fullmatch(email) or email in {PATIENT, DOCTOR, *config.LOCAL_ACCOUNTS}:
        raise HTTPException(422, "Enter a valid email address available for registration.")
    if len(payload.password) < 12 or not payload.name.strip():
        raise HTTPException(422, "Enter your display name and a password of at least 12 characters.")
    user = identifier()
    hashed = password_hash(payload.password)
    try:
        with connect() as db:
            db.execute("INSERT INTO users(id,email,password,role,name) VALUES(?,?,?,?,?)",
                       (user, email, hashed, payload.role, payload.name.strip()))
            if payload.role == "patient":
                db.execute("INSERT INTO health_profiles(id,owner,name,relationship) VALUES(?,?,?,'self')",
                           (user, user, payload.name.strip()))
            else:
                db.execute("INSERT INTO professional_profiles(doctor) VALUES(?)", (user,))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "That account could not be registered.") from None
    new_session(request, response, user)
    return {"role": payload.role}


@router.post("/login", status_code=204)
def login(payload: Login, request: Request, response: Response):
    rate_limit("login", 20, 60)
    with connect() as db:
        row = db.execute("SELECT id,password FROM users WHERE email=?", (payload.email.strip().lower(),)).fetchone()
    if (not verify_password(payload.password, row["password"] if row else DUMMY)
            or not row or not config.uses_local_account(request, payload.email.strip().lower())):
        raise HTTPException(401, "Email or password is incorrect.")
    new_session(request, response, row["id"], verified_password=row["password"])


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
    new_session(request, response, actor.id, verified_password=replacement)


@router.get("/dashboard")
def dashboard(request: Request):
    actor = require(request)
    with connect() as db:
        current_time = now()
        schedule = [row for row in reversed(visits(db, actor))
                    if row["status"] == "booked" and row["starts"] >= current_time]
        common = {"upcoming": schedule[:4], "unread": db.execute(
            "SELECT count(*) FROM notifications WHERE recipient=? AND read=0", (actor.id,),
        ).fetchone()[0]}
        if actor.role == "patient":
            allowed = consent(db, actor.id, "records")
            reports = db.execute(
                "SELECT id,label FROM reports WHERE coalesce(profile,patient)=? AND saved=1 ORDER BY created DESC,id", (actor.id,)
            ).fetchall() if allowed else []
            reading = db.execute("SELECT kind,value,unit,observed FROM tracked_health WHERE profile=? ORDER BY observed DESC LIMIT 1",
                                 (actor.id,)).fetchone() if allowed else None
            return {**common, "consent": allowed, "records": record_summary(db, actor.id) if allowed else {},
                    "report_count": len(reports), "reports": [dict(row) for row in reports[:3]],
                    "latest_measurement": dict(reading) if reading else None}
        patients = db.execute("""
            SELECT p.*,u.demo,c.scopes,c.id AS care FROM care_requests c
            JOIN health_profiles p ON p.id=c.profile JOIN users u ON u.id=p.owner
            JOIN professional_profiles d ON d.doctor=c.doctor
            JOIN consents g ON g.patient=p.owner AND g.scope='records' AND g.grantee='self' AND g.granted=1
            WHERE c.doctor=? AND c.state='accepted' AND d.status IN ('verified','demo') ORDER BY p.name
        """, (actor.id,))
        pending = db.execute("""SELECT count(*) FROM care_requests c JOIN health_profiles p ON p.id=c.profile
            JOIN consents g ON g.patient=p.owner AND g.scope='records' AND g.grantee='self' AND g.granted=1
            WHERE c.doctor=? AND c.state='pending'""", (actor.id,)).fetchone()[0]
        return {**common, "pending_consultations": pending,
                "patients": [{"id": row["id"], "name": row["name"], "demo": row["demo"], "care": row["care"],
                              "records": summary(db, row, set(json.loads(row["scopes"])) & {"history", "medication"})}
                             for row in patients]}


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
            db.execute("DELETE FROM reports WHERE patient=? AND saved=0", (actor.id,))
            db.execute("UPDATE consents SET granted=0 WHERE patient=? AND scope='doctor'", (actor.id,))
            db.execute("""UPDATE booked_visits SET status='cancelled',updated=unixepoch() WHERE status='booked'
                AND care IN (SELECT c.id FROM care_requests c JOIN health_profiles p ON p.id=c.profile WHERE p.owner=?)
                AND slot IN (SELECT id FROM consultation_slots WHERE starts>unixepoch())""", (actor.id,))
            db.execute("""UPDATE care_requests SET state='revoked',scopes='[]' WHERE state IN ('pending','accepted')
                        AND profile IN (SELECT id FROM health_profiles WHERE owner=?)""", (actor.id,))
            db.execute("""UPDATE caregiver_grants SET active=0,updated=unixepoch()
                        WHERE profile IN (SELECT id FROM health_profiles WHERE owner=?)""", (actor.id,))
