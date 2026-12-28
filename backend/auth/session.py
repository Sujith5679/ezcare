import hashlib
import hmac
import re
import secrets
import time
from dataclasses import dataclass

from fastapi import HTTPException, Request, Response

from .. import config
from ..database import connect, identifier

COOKIE = "ezcare_simple"
SESSION_SECONDS = 60 * 60 * 24 * 7
GUEST_SECONDS = 60 * 60 * 12
EMAIL = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", re.I)


@dataclass(frozen=True)
class Actor:
    session: str
    id: str | None
    email: str | None
    role: str
    name: str
    demo: bool

    @property
    def owner(self):
        return f"user:{self.id}" if self.id else f"guest:{self.session}"


def password_hash(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2)
    return f"scrypt:{salt.hex()}:{key.hex()}"


DUMMY = password_hash("timing-only dummy")


def verify_password(password, stored):
    _, salt, _ = stored.split(":")
    return hmac.compare_digest(password_hash(password, bytes.fromhex(salt)), stored)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def get_actor(request: Request):
    token = request.cookies.get(COOKIE)
    if not token or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return None
    with connect() as db:
        row = db.execute(
            "SELECT s.id AS session,u.id,u.email,u.role,u.name,u.demo FROM sessions s "
            "LEFT JOIN users u ON s.user_id=u.id WHERE s.token_hash=? AND s.expires>unixepoch() "
            "AND (s.user_id IS NULL OR u.active=1)",
            (token_hash(token),),
        ).fetchone()
    if row is None or not config.uses_local_account(request, row["email"]):
        return None
    if row["role"] == "admin" and not is_loopback(request):
        return None
    return Actor(row["session"], row["id"], row["email"], row["role"] or "guest",
                 row["name"] or "Guest", bool(row["demo"]))


def require(request, role=None):
    actor = get_actor(request)
    if not actor or not actor.id:
        raise HTTPException(401, "Sign in to continue.")
    if role and actor.role != role:
        raise HTTPException(403, "This action is unavailable for your account.")
    return actor


def is_loopback(request):
    return request.client is not None and request.client.host in {"127.0.0.1", "::1"}


def new_session(request: Request, response: Response, user_id=None, *, verified_password=None):
    previous = get_actor(request)
    token = secrets.token_urlsafe(32)
    duration = SESSION_SECONDS if user_id else GUEST_SECONDS
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if verified_password is not None and not db.execute(
            "SELECT 1 FROM users WHERE id=? AND password=? AND active=1", (user_id, verified_password)
        ).fetchone():
            raise HTTPException(401, "Your credentials changed. Sign in again.")
        if previous:
            remove(db, previous)
        db.execute(
            "INSERT INTO sessions VALUES (?,?,?,?)",
            (identifier(), token_hash(token), user_id, int(time.time()) + duration),
        )
    response.set_cookie(COOKIE, token, max_age=duration, httponly=True,
                        samesite="strict", path="/")


def remove(db, actor):
    db.execute("DELETE FROM sessions WHERE id=?", (actor.session,))
    if not actor.id:
        db.execute("DELETE FROM conversations WHERE owner=?", (actor.owner,))
