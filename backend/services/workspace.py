import json
from datetime import UTC, datetime

from fastapi import HTTPException

from ..database import consent, identifier
from .record_access import consultation_stamp, profile_stamp, stamp

SCOPES = frozenset({"history", "medication", "reports", "tracking", "intake"})


def fail(status, message):
    raise HTTPException(status, message)


def timestamp(value):
    if value.utcoffset() is None:
        fail(422, "Include a time zone for dates and times.")
    return int(value.timestamp())


def now():
    return int(datetime.now(UTC).timestamp())


def subject(db, actor, profile=None, *, write=False, owner=False, records=True):
    if actor.role != "patient":
        fail(403, "Use a patient account to open this workspace.")
    key = profile or actor.id
    if records and key != actor.id:
        stamp(db, "caregiver", f"{key}:{actor.id}")
    if key == actor.id:
        db.execute("""INSERT OR IGNORE INTO health_profiles(id,owner,name,relationship)
                      VALUES(?,?,?,'self')""", (key, actor.id, actor.name))
    row = db.execute("""SELECT p.*,g.permission FROM health_profiles p JOIN users u ON u.id=p.owner AND u.active=1
                         LEFT JOIN caregiver_grants g
                         ON g.profile=p.id AND g.caregiver=? AND g.active=1 WHERE p.id=?""",
                     (actor.id, key)).fetchone()
    if not row or (row["owner"] != actor.id and
                   (owner or not row["permission"] or (write and row["permission"] != "manage"))):
        fail(404, "Profile not found.")
    if records:
        profile_stamp(db, row)
        if not consent(db, row["owner"], "records"):
            fail(403, "The profile owner must enable local record consent.")
    return row


def clear_profile_context(db, *, profile=None, owner=None, caregiver=None):
    """Discard cached chat selections and observations when their authorization is withdrawn."""
    db.execute("""UPDATE messages SET metadata=json_remove(metadata,'$._context')
        WHERE json_extract(metadata,'$._context.profile') IN
            (SELECT id FROM health_profiles WHERE id=? OR owner=?)
        AND (? IS NULL OR conversation IN (SELECT id FROM conversations WHERE owner=?))""",
        (profile, owner, caregiver, caregiver))


def professional(db, doctor):
    return db.execute("""SELECT p.*,u.name,u.demo,u.active FROM professional_profiles p JOIN users u ON u.id=p.doctor
                         WHERE p.doctor=?""", (doctor,)).fetchone()


def verified_doctor(db, doctor, demo=False):
    row = professional(db, doctor)
    if not row or not row["active"] or (row["status"] != "verified" and not (demo and row["status"] == "demo")):
        fail(403, "This doctor account needs an approved professional profile.")
    return row


def link(db, actor, care, *, active=True, record_scope=None):
    if active:
        stamp(db, "care", care)
    row = db.execute("""SELECT c.*,p.owner,p.name FROM care_requests c
                        JOIN health_profiles p ON p.id=c.profile WHERE c.id=?""", (care,)).fetchone()
    if not row or actor.id not in (row["owner"], row["doctor"]):
        fail(404, "Consultation not found.")
    if active:
        consultation_stamp(db, row)
    if active and (row["state"] != "accepted" or not consent(db, row["owner"], "records") or not db.execute(
        "SELECT 1 FROM users WHERE id=? AND active=1", (row["owner"],)
    ).fetchone()):
        fail(403, "Active sharing consent and an accepted consultation are required.")
    if active:
        doctor = professional(db, row["doctor"])
        if not doctor or not doctor["active"] or doctor["status"] not in {"verified", "demo"}:
            fail(403, "The doctor's current credential revision needs approval.")
    if record_scope and actor.id == row["doctor"] and record_scope not in json.loads(row["scopes"]):
        fail(403, "The patient has not shared this record category.")
    return row


def notify(db, recipient, text, page):
    db.execute("INSERT INTO notifications(id,recipient,body,page) VALUES(?,?,?,?)",
               (identifier(), recipient, text, page))


def summary(db, profile, scopes):
    """Read a deterministic, scope-bound chart. No patient text reaches Groq."""
    result = {}
    for category in ("history", "medication"):
        if category in scopes:
            result[category] = [
                {"id": row["id"], **json.loads(row["payload"])}
                for row in db.execute("""SELECT id,payload FROM records WHERE coalesce(profile,patient)=?
                                      AND kind=? ORDER BY rowid DESC LIMIT 80""", (profile["id"], category))
            ]
    if "history" in scopes:
        result["allergies"] = profile["allergies"]
        result["year_of_birth"] = profile["year_of_birth"]
        for key in ("surgical_history","family_history"):
            if profile[key]:
                result[key] = profile[key]
    if "reports" in scopes:
        result["reports"] = [dict(row) for row in db.execute(
            "SELECT id,label,created FROM reports WHERE coalesce(profile,patient)=? AND saved=1 ORDER BY created DESC LIMIT 20",
            (profile["id"],),
        )]
    if "tracking" in scopes:
        result["tracking"] = [dict(row) for row in db.execute(
            "SELECT id,kind,value,unit,observed,note FROM tracked_health WHERE profile=? ORDER BY observed DESC LIMIT 40",
            (profile["id"],),
        )]
    if "intake" in scopes:
        result["intake"] = [dict(row) for row in db.execute(
            "SELECT id,description,duration,severity,urgent,created FROM symptom_intakes WHERE profile=? ORDER BY created DESC LIMIT 20",
            (profile["id"],),
        )]
        for entry in result["intake"]:
            entry["answers"] = {row["question"]:row["answer"] for row in db.execute(
                "SELECT question,answer FROM intake_answers WHERE entry=?", (entry["id"],))}
    return result


def visits(db, actor):
    owner_check = "c.doctor=?" if actor.role == "doctor" else "p.owner=?"
    return [dict(row) for row in db.execute(f"""
        SELECT v.*,s.starts,s.ends,s.mode,
        CASE WHEN ?='doctor' AND (c.state<>'accepted' OR NOT EXISTS (
            SELECT 1 FROM consents g WHERE g.patient=p.owner AND g.scope='records'
                AND g.grantee='self' AND g.granted=1
        )) THEN 'Sharing ended' ELSE p.name END AS patient,u.name AS doctor
        FROM booked_visits v JOIN consultation_slots s ON s.id=v.slot
        JOIN care_requests c ON c.id=v.care JOIN health_profiles p ON p.id=c.profile
        JOIN users u ON u.id=c.doctor WHERE {owner_check}
        ORDER BY s.starts DESC LIMIT 100""", (actor.role, actor.id))]


def confirmed(value):
    if value is not True:
        fail(422, "Confirm this action before continuing.")
