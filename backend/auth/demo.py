import json
import secrets

from .. import config
from ..database import connect, identifier, initialize
from .session import password_hash, verify_password

PATIENT = "patient2@ezcare.test"
DOCTOR = "doctor2@ezcare.test"
CREDENTIALS = config.DATA / "demo-credentials.json"


def seed():
    # Reserve both demonstration email addresses in public registration.
    initialize()
    provision_local_development()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        existing = {row["email"]: row for row in db.execute(
            "SELECT * FROM users WHERE email IN (?,?) AND demo=1", (PATIENT, DOCTOR)
        )}
        if len(existing) == 2:
            return
        saved = json.loads(CREDENTIALS.read_text(encoding="utf-8")) if CREDENTIALS.exists() else {}
        details = {}
        for email, role, name in (
            (PATIENT, "patient", "Aarav Demo"),
            (DOCTOR, "doctor", "Dr. Meera Demo"),
        ):
            if email in existing:
                row = existing[email]
                password = saved.get(email)
                if password and verify_password(password, row["password"]):
                    details[email] = password
                continue
            details[email] = saved.get(email) or secrets.token_urlsafe(18)
            db.execute("INSERT INTO users(id,email,password,role,name,demo) VALUES(?,?,?,?,?,1)",
                       (identifier(), email, password_hash(details[email]), role, name))
        patient, doctor = [db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()[0]
                           for email in (PATIENT, DOCTOR)]
        db.execute("INSERT OR IGNORE INTO consents(patient,scope,grantee,granted) VALUES(?,?,?,1)",
                   (patient, "records", "self"))
        db.execute("INSERT OR IGNORE INTO consents(patient,scope,grantee,granted) VALUES(?,?,?,1)",
                   (patient, "doctor", doctor))
        db.execute("INSERT OR IGNORE INTO health_profiles(id,owner,name,relationship) VALUES(?,?,?,'self')",
                   (patient, patient, "Aarav Demo"))
        db.execute("INSERT OR IGNORE INTO professional_profiles(doctor,status,specialty) VALUES(?,'demo','General medicine')",
                   (doctor,))
        db.execute("""INSERT OR IGNORE INTO care_requests(id,profile,doctor,reason,state,scopes)
                      VALUES(?,?,?,'Fictional demonstration','accepted','["history","medication","reports","tracking","intake"]')""",
                   (f"demo-link:{patient}:{doctor}", patient, doctor))
        for kind, title, note in (
            ("history", "Fictional medical history", "Sample annual health review."),
            ("medication", "Fictional medication record", "Sample entry for interface demonstration."),
            ("appointment", "Sample appointment", "Simulated · no appointment was booked."),
            ("followup", "Sample follow-up", "Simulated reminder to review the sample report."),
        ):
            db.execute("INSERT OR IGNORE INTO records(id,patient,kind,payload) VALUES(?,?,?,?)",
                       (f"demo:{patient}:{kind}", patient, kind, json.dumps({"title": title, "note": note})))
        temp = CREDENTIALS.with_suffix(".tmp")
        temp.write_text(json.dumps(details, indent=2), encoding="utf-8")
        temp.replace(CREDENTIALS)


def provision_local_development():
    from .local_development import provision

    provision()


if __name__ == "__main__":
    seed()
