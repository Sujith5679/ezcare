"""Provision the optional local accounts from a private store of password hashes."""

import json
import re

from .. import config
from ..database import connect, identifier


def hash_file():
    return config.DATA / "local-account-hashes.json"


def provision():
    emails = config.LOCAL_ACCOUNTS
    if not config.LOCAL_DEVELOPMENT or not hash_file().is_file():
        if not config.LOCAL_DEVELOPMENT:
            with connect() as db:
                db.execute("""DELETE FROM sessions WHERE user_id IN
                    (SELECT id FROM users WHERE email IN (?,?,?,?))""", config.ALL_LOCAL_ACCOUNTS)
        return
    passwords = json.loads(hash_file().read_bytes())
    if set(passwords) != set(emails) or not all(isinstance(value, str) and re.fullmatch(
            r"scrypt:[0-9a-f]{32}:[0-9a-f]{128}", value) for value in passwords.values()):
        raise ValueError("Invalid local account hash file. Run scripts.configure_local_accounts.")

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        keys = []
        created = []
        for email, role, name in zip(
            emails, ("patient", "doctor"), ("Leena Menon", "Dr. Nikhil Rao"), strict=True
        ):
            row = db.execute("SELECT id,role,demo,password FROM users WHERE email=?", (email,)).fetchone()
            if row and (row["role"] != role or not row["demo"]):
                raise ValueError("A reserved local email belongs to an existing regular account.")
            key = row["id"] if row else identifier()
            keys.append(key)
            created.append(row is None)
            if row is None:
                db.execute("INSERT INTO users(id,email,password,role,name,demo) VALUES(?,?,?,?,?,1)",
                           (key, email, passwords[email], role, name))
            elif row["password"] != passwords[email]:
                db.execute("UPDATE users SET password=? WHERE id=?", (passwords[email], key))
                db.execute("DELETE FROM sessions WHERE user_id=?", (key,))
        patient, doctor = keys
        db.execute("""INSERT OR IGNORE INTO health_profiles(id,owner,name,relationship,year_of_birth,allergies,preferred_doctor)
                      VALUES(?,?,?,'self',1988,?,?)""",
                   (patient, patient, "Leena Menon", "No allergies recorded", doctor))
        db.execute("""INSERT OR IGNORE INTO professional_profiles(doctor,qualification,specialty,registration,
                      authority,affiliation,preferences,status) VALUES(?,?,?,?,?,?,?,'demo')""",
                   (doctor, "General practice", "Primary care", "", "", "Lakeview Family Clinic", "In-app consultations"))
        if not created[0]:
            return
        db.execute("INSERT INTO consents(patient,scope,grantee,granted) VALUES(?,'records','self',1)", (patient,))
        db.execute("""INSERT INTO care_requests(id,profile,doctor,reason,state,scopes) VALUES(?,?,?,?,'accepted',
                      '["history","medication","reports","tracking","intake"]')""",
                   (f"demo-link:{patient}:{doctor}", patient, doctor, "Review activity and sleep notes"))
        for kind, title, note in (
            ("history", "Annual health review", "Uses a simple diary to track sleep and evening walks."),
            ("medication", "Saline nasal spray", "Recorded by the patient as an existing over-the-counter item."),
        ):
            db.execute("INSERT INTO records(id,patient,kind,payload) VALUES(?,?,?,?)",
                       (f"demo:{patient}:{kind}", patient, kind, json.dumps({"title": title, "note": note})))
        db.execute("""INSERT INTO reminders(id,profile,title,due) VALUES(?,?,?,unixepoch()+172800)""",
                   (identifier(), patient, "Bring recent activity and sleep notes to the next review"))
