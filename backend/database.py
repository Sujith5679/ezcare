import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('patient','doctor','admin')), name TEXT NOT NULL,
  demo INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions(
  id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE,
  user_id TEXT REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS user_online_assistance(
  user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS guest_online_assistance(
  session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE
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
        db.execute("PRAGMA secure_delete=ON")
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
        services = Path(__file__).parent / "services"
        db.executescript((services / "workspace_schema.sql").read_text(encoding="utf-8"))
        widen_account_and_care_states(db)
        db.execute("BEGIN IMMEDIATE")
        for table, columns in PRODUCT_COLUMNS.items():
            present = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
            for column, declaration in columns.items():
                if column not in present:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")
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
        db.executescript((services / "product_schema.sql").read_text(encoding="utf-8"))
        note_columns = {row["name"] for row in db.execute("PRAGMA table_info(memory_notes)")}
        for name, default in (("category", "observation"), ("state", "unspecified")):
            if name not in note_columns:
                db.execute(f"ALTER TABLE memory_notes ADD COLUMN {name} TEXT NOT NULL DEFAULT '{default}'")
        db.executescript((services / "chat_schema.sql").read_text(encoding="utf-8"))
        batch_columns = {row["name"] for row in db.execute("PRAGMA table_info(chat_attachment_batches)")}
        if "invalidated" not in batch_columns:
            db.execute("ALTER TABLE chat_attachment_batches ADD COLUMN invalidated INTEGER NOT NULL DEFAULT 0")
        install_report_cleanup(db)
        install_chat_access_revisions(db)
        db.execute("DELETE FROM reports WHERE saved=0 AND created <= unixepoch()-86400")
        db.execute("DELETE FROM guest_reports WHERE expires<=unixepoch()")
        db.execute("""INSERT INTO draft_history(draft,revision,kind,origin,body,state,due,note)
            SELECT d.id,d.revision,d.kind,d.origin,d.body,d.state,d.due,d.review_note FROM clinical_drafts d
            WHERE NOT EXISTS (SELECT 1 FROM draft_history h WHERE h.draft=d.id)""")


def install_chat_access_revisions(db):
    db.execute("""CREATE TABLE IF NOT EXISTS chat_access_revisions(
        kind TEXT NOT NULL, subject TEXT NOT NULL, revision INTEGER NOT NULL,
        PRIMARY KEY(kind, subject))""")
    # Trigger epochs catch revoke-and-regrant races in the same clock tick.
    for kind, table, key, update, condition in (
        ("consent", "consents", "{row}.patient", "granted", "{row}.scope='records' AND {row}.grantee='self'"),
        ("caregiver", "caregiver_grants", "{row}.profile || ':' || {row}.caregiver", "permission,active", "1"),
        ("care", "care_requests", "{row}.id", "state,scopes", "1"),
        ("report", "reports", "{row}.id", "saved,corrections", "1"),
        ("guest_report", "guest_reports", "{row}.id", "extraction,expires", "1"),
    ):
        for name, event, row in (("insert", "INSERT", "NEW"), ("update", f"UPDATE OF {update}", "NEW"),
                                 ("delete", "DELETE", "OLD")):
            identity = key.format(row=row)
            if name == "delete" and kind in {"report", "guest_report"}:
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS chat_access_{kind}_forget AFTER DELETE ON {table}
                    BEGIN DELETE FROM chat_access_revisions WHERE kind='{kind}' AND subject={identity}; END""")
                continue
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS chat_access_{kind}_{name} AFTER {event} ON {table}
                WHEN {condition.format(row=row)}
                BEGIN
                    INSERT INTO chat_access_revisions VALUES('{kind}',{identity},1)
                    ON CONFLICT(kind,subject) DO UPDATE SET revision=revision+1;
                END""")


def install_report_cleanup(db):
    # Batch tombstones keep old upload receipts from creating a deleted file again.
    for table in ("reports", "guest_reports"):
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_clear_chat_on_delete AFTER DELETE ON {table}
            BEGIN
                UPDATE chat_attachment_batches SET invalidated=1 WHERE EXISTS (
                    SELECT 1 FROM chat_attachment_files f WHERE f.report=OLD.id
                    AND f.session=chat_attachment_batches.session AND f.batch=chat_attachment_batches.id
                );
                DELETE FROM chat_attachment_files WHERE report=OLD.id;
                UPDATE messages SET metadata=json_remove(metadata,'$._context')
                WHERE json_extract(metadata,'$._context.document')=OLD.id;
                DELETE FROM conversation_actions
                WHERE json_extract(grant_json,'$.params.report')=OLD.id
                   OR json_extract(grant_json,'$.params.args.report')=OLD.id;
            END""")


PRODUCT_COLUMNS = {
    "users": {"active": "INTEGER NOT NULL DEFAULT 1"},
    "user_online_assistance": {"enabled": "INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1))"},
    "guest_online_assistance": {"enabled": "INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1))"},
    "health_profiles": {name: "TEXT NOT NULL DEFAULT ''" for name in
                        ("surgical_history", "family_history", "emergency_contact")},
    "professional_profiles": {
        **{field: "TEXT NOT NULL DEFAULT ''" for field in ("location", "languages", "bio")},
        "experience": "INTEGER", "fee": "INTEGER", "listed": "INTEGER NOT NULL DEFAULT 0",
    },
    "credential_reviews": {"reviewer": "TEXT REFERENCES users(id) ON DELETE SET NULL"},
    "records": {"created": "INTEGER", "updated": "INTEGER"},
}
PRODUCT_COLUMNS["health_profiles"]["revised_at"] = "INTEGER"


def widen_account_and_care_states(db):
    enums = {
        "users": ("'patient','doctor'", "'patient','doctor','admin'"),
        "professional_profiles": ("'pending','verified','rejected','demo'", "'pending','verified','rejected','demo','clarification'"),
        "credential_reviews": ("'verified','rejected'", "'verified','rejected','clarification'"),
        "care_requests": ("'pending','accepted','declined','revoked'", "'pending','accepted','declined','revoked','clarification','closed'"),
    }
    db.execute("PRAGMA foreign_keys=OFF")
    db.execute("BEGIN IMMEDIATE")
    for table, (old, new) in enums.items():
        definition = db.execute("SELECT sql FROM sqlite_master WHERE name=? AND type='table'", (table,)).fetchone()[0]
        if new in definition:
            continue
        if old not in definition:
            raise ValueError(f"Unexpected {table} schema. Preserve the database and inspect before upgrading.")
        indexes = [row[0] for row in db.execute(
            "SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (table,))]
        replacement = f"v03_{table}"
        db.execute(f"CREATE TABLE {replacement}" + definition[definition.index("("):].replace(old, new, 1))
        db.execute(f"INSERT INTO {replacement} SELECT * FROM {table}")
        db.execute(f"DROP TABLE {table}")
        db.execute(f"ALTER TABLE {replacement} RENAME TO {table}")
        for statement in indexes:
            db.execute(statement.replace("'pending','accepted'", "'pending','accepted','clarification'")
                       if table == "care_requests" else statement)
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Database relationships did not pass migration checks.")
    db.commit()
    db.execute("PRAGMA foreign_keys=ON")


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
