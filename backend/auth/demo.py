import json
import secrets

from .. import config
from ..database import connect, identifier, initialize
from .session import password_hash, verify_password

PATIENT = "patient2@ezcare.test"
DOCTOR = "doctor2@ezcare.test"
CREDENTIALS = config.DATA / "demo-credentials.json"
PATIENT_NAME = "Aarav Kulkarni"
DOCTOR_NAME = "Dr. Meera Iyer"


def seed():
    if config.FICTIONAL_DEMO:
        from scripts.seed_demo_clinic import provision

        provision()
        return
    # Reserve both demonstration email addresses in public registration.
    initialize()
    provision_local_development()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        existing = {row["email"]: row for row in db.execute(
            "SELECT * FROM users WHERE email IN (?,?) AND demo=1", (PATIENT, DOCTOR)
        )}
        for email, old, current in ((PATIENT, "Aarav Demo", PATIENT_NAME), (DOCTOR, "Dr. Meera Demo", DOCTOR_NAME)):
            fixture = existing.get(email)
            if fixture and fixture["name"] == old:
                db.execute("UPDATE users SET name=? WHERE id=?", (current, fixture["id"]))
                db.execute("UPDATE health_profiles SET name=? WHERE id=? AND owner=? AND name=?",
                           (current, fixture["id"], fixture["id"], old))
        if PATIENT in existing:
            patient_id = existing[PATIENT]["id"]
            for kind, old, current in (
                ("history", "Fictional medical history", {"title": "Annual health review", "note": "Recorded in this fictional chart."}),
                ("medication", "Fictional medication record", {"title": "Saline nasal spray", "note": "Recorded in this fictional chart."}),
            ):
                key = f"demo:{patient_id}:{kind}"
                db.execute("UPDATE records SET payload=? WHERE id=? AND json_extract(payload,'$.title')=?",
                           (json.dumps(current), key, old))
        if len(existing) == 2:
            return
        saved = json.loads(CREDENTIALS.read_text(encoding="utf-8")) if CREDENTIALS.exists() else {}
        details = {}
        for email, role, name in (
            (PATIENT, "patient", PATIENT_NAME),
            (DOCTOR, "doctor", DOCTOR_NAME),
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
                   (patient, patient, PATIENT_NAME))
        db.execute("INSERT OR IGNORE INTO professional_profiles(doctor,status,specialty) VALUES(?,'demo','General medicine')",
                   (doctor,))
        db.execute("""INSERT OR IGNORE INTO care_requests(id,profile,doctor,reason,state,scopes)
                      VALUES(?,?,?,'Annual health review','accepted','["history","medication","reports","tracking","intake"]')""",
                   (f"demo-link:{patient}:{doctor}", patient, doctor))
        for kind, title, note in (
            ("history", "Annual health review", "Recorded in this fictional chart."),
            ("medication", "Saline nasal spray", "Recorded in this fictional chart."),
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
