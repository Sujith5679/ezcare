import json
import sqlite3
from contextlib import contextmanager
from uuid import uuid4

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('patient','doctor')), name TEXT NOT NULL,
  demo INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions(
  id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE,
  user_id TEXT REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS consents(
  patient TEXT NOT NULL REFERENCES users(id), scope TEXT NOT NULL,
  grantee TEXT NOT NULL, granted INTEGER NOT NULL, updated INTEGER NOT NULL DEFAULT (unixepoch()),
  PRIMARY KEY(patient,scope,grantee)
);
CREATE TABLE IF NOT EXISTS conversations(
  id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
  updated INTEGER NOT NULL DEFAULT (unixepoch()), revision INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS conversation_owner ON conversations(owner,updated);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, conversation TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  role TEXT NOT NULL, text TEXT NOT NULL, metadata TEXT NOT NULL DEFAULT '{}',
  shareable INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS records(
  id TEXT PRIMARY KEY, patient TEXT NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL CHECK(kind IN ('history','medication','followup','appointment')),
  payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports(
  id TEXT PRIMARY KEY, patient TEXT NOT NULL REFERENCES users(id), label TEXT NOT NULL,
  extraction TEXT NOT NULL, corrections TEXT NOT NULL DEFAULT '{}',
  saved INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE TABLE IF NOT EXISTS report_files(
  report TEXT PRIMARY KEY REFERENCES reports(id) ON DELETE CASCADE,
  mime TEXT NOT NULL, body BLOB NOT NULL
);
"""


@contextmanager
def connect():
    db = sqlite3.connect(config.DB, timeout=8)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            yield db
    finally:
        db.close()


def initialize():
    config.validate()
    config.DB.parent.mkdir(parents=True, exist_ok=True)
    config.UPLOADS.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        db.execute("DELETE FROM conversations WHERE owner LIKE 'guest:%' AND owner NOT IN "
                   "(SELECT 'guest:' || id FROM sessions WHERE expires > unixepoch())")
        db.execute("DELETE FROM sessions WHERE expires <= unixepoch()")
        db.execute("DELETE FROM reports WHERE saved=0 AND created <= unixepoch()-86400")


def identifier():
    return uuid4().hex


def record_summary(db, patient, kinds=None):
    records = {kind: [] for kind in (kinds or ("history", "medication", "followup", "appointment"))}
    for row in db.execute("SELECT kind,payload FROM records WHERE patient=? ORDER BY id", (patient,)):
        if row["kind"] in records:
            records[row["kind"]].append(json.loads(row["payload"]))
    return records


def consent(db, patient, scope, grantee="self"):
    row = db.execute(
        "SELECT granted FROM consents WHERE patient=? AND scope=? AND grantee=?",
        (patient, scope, grantee),
    ).fetchone()
    return bool(row and row["granted"])
