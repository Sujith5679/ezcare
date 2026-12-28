import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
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
        db.executescript((Path(__file__).parent / "services/workspace_schema.sql").read_text(encoding="utf-8"))
        db.execute("BEGIN IMMEDIATE")
        if not any(row["name"] == "profile" for row in db.execute("PRAGMA table_info(reports)")):
            db.execute("ALTER TABLE reports ADD COLUMN profile TEXT REFERENCES health_profiles(id)")
        if not any(row["name"] == "profile" for row in db.execute("PRAGMA table_info(records)")):
            db.execute("ALTER TABLE records ADD COLUMN profile TEXT REFERENCES health_profiles(id)")
        if not any(row["name"] == "doctor_visible" for row in db.execute("PRAGMA table_info(clinical_drafts)")):
            db.execute("ALTER TABLE clinical_drafts ADD COLUMN doctor_visible INTEGER NOT NULL DEFAULT 1")
        db.execute("CREATE INDEX IF NOT EXISTS reports_by_profile ON reports(profile, patient, saved)")
        db.execute("DELETE FROM conversations WHERE owner LIKE 'guest:%' AND owner NOT IN "
                   "(SELECT 'guest:' || id FROM sessions WHERE expires > unixepoch())")
        db.execute("DELETE FROM sessions WHERE expires <= unixepoch()")
        db.execute("DELETE FROM reports WHERE saved=0 AND created <= unixepoch()-86400")
        db.execute("DELETE FROM guest_reports WHERE expires<=unixepoch()")
        db.execute("""INSERT OR IGNORE INTO health_profiles(id,owner,name,relationship)
                       SELECT id,id,name,'self' FROM users WHERE role='patient'""")
        db.execute("""INSERT OR IGNORE INTO professional_profiles(doctor,status)
                       SELECT id,CASE WHEN demo=1 THEN 'demo' ELSE 'pending' END FROM users WHERE role='doctor'""")
        # Preserve grandfathered fictional relationships. Real grants use the consent UI.
        db.execute("""INSERT OR IGNORE INTO care_requests(id,profile,doctor,reason,state,scopes)
            SELECT 'demo-link:' || c.patient || ':' || c.grantee,c.patient,c.grantee,'Fictional demonstration', 'accepted',
                   '["history","medication","reports","tracking","intake"]'
            FROM consents c JOIN users p ON p.id=c.patient AND p.demo=1
             JOIN users d ON d.id=c.grantee AND d.demo=1
            WHERE c.scope='doctor' AND c.granted=1""")


def identifier():
    return uuid4().hex


def record_summary(db, patient, kinds=None):
    records = {kind: [] for kind in (kinds or ("history", "medication", "followup", "appointment"))}
    for row in db.execute("SELECT kind,payload FROM records WHERE patient=? AND coalesce(profile,patient)=? ORDER BY id",
                          (patient, patient)):
        if row["kind"] in records:
            records[row["kind"]].append(json.loads(row["payload"]))
    return records


def consent(db, patient, scope, grantee="self"):
    row = db.execute(
        "SELECT granted FROM consents WHERE patient=? AND scope=? AND grantee=?",
        (patient, scope, grantee),
    ).fetchone()
    return bool(row and row["granted"])
