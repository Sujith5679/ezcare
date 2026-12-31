"""Populate the isolated v0.5.1 fictional clinic once."""
from datetime import UTC, datetime, timedelta
import hashlib
import json

from backend import config
from backend.api.reports import render
from backend.auth.session import password_hash
from backend.database import connect, identifier, initialize
from backend.services.documents.contracts import Extraction, Line, Page
from backend.sources import readonly
from scripts.seed_track_b import REPORT_LINES, report_pdf

IDENTITIES = (
    ("patient", "Maya Rao", "patient"),
    ("doctor", "Dr. Aarav Iyer", "doctor"),
    ("admin", "Demo Clinic Administrator", "admin"),
    ("family", "Dev Rao", "patient"),
    ("dermatologist", "Dr. Sara Menon", "doctor"),
    ("cardiologist", "Dr. Kiran Shah", "doctor"),
)
DAY = 86_400
SCOPES = json.dumps(["history", "medication", "reports", "tracking", "intake"])


def add_report(db, patient, profile, title, lines, timestamp):
    original = report_pdf(lines)
    extracted = render(Extraction(sha256=hashlib.sha256(original).hexdigest(),
                                  pages=(Page(number=1, method="embedded_pdf_text",
                                              lines=tuple(Line(text=line) for line in lines)),)))
    key = identifier()
    db.execute("INSERT INTO reports(id,patient,profile,label,extraction,saved,created) VALUES(?,?,?,?,?,1,?)",
               (key, patient, profile, title, json.dumps(extracted), timestamp))
    db.execute("INSERT INTO report_files VALUES (?,'application/pdf',?)", (key, original))


def clinic(db, people, start):
    p, d, f, skin, heart, admin = (people[key] for key in ("patient", "doctor", "family", "dermatologist", "cardiologist", "admin"))
    old = start - 365 * DAY
    for key, owner, name, relationship, year, allergy, doctor in (
        (p, p, "Maya Rao", "self", 1987, "Patient reports adhesive sensitivity.", d),
        (f, f, "Dev Rao", "self", 1959, "No allergy entered in this fictional profile.", d),
    ):
        db.execute("""INSERT INTO health_profiles(id,owner,name,relationship,year_of_birth,allergies,preferred_doctor,
                   created,revised_at,family_history,emergency_contact)
                   VALUES(?,?,?,?,?,?,?,?,?,'Fictional family history recorded at onboarding.','Demo household contact')""",
                   (key, owner, name, relationship, year, allergy, doctor, old, start - 35 * DAY))
        db.execute("INSERT INTO consents(patient,scope,grantee,granted,updated) VALUES(?,'records','self',1,?)", (key, old))
    dependent = identifier()
    db.execute("""INSERT INTO health_profiles(id,owner,name,relationship,year_of_birth,allergies,
               preferred_doctor,created) VALUES(?,?,'Asha Rao','daughter',2015,'No allergy recorded.',?,?)""",
               (dependent, p, d, old))
    db.execute("INSERT INTO caregiver_grants(profile,caregiver,permission,updated) VALUES(?,?,'read',?)",
               (f, p, old + 9 * DAY))
    db.execute("INSERT INTO caregiver_grants(profile,caregiver,permission,updated) VALUES(?,?,'manage',?)",
               (dependent, f, old + 9 * DAY))
    for index, (doctor, specialty) in enumerate(((d, "general_medicine"), (skin, "dermatology"), (heart, "cardiology")), 1):
        db.execute("""INSERT INTO professional_profiles(doctor,qualification,specialty,registration,authority,
                   affiliation,preferences,status,location,languages,bio,experience,fee,listed)
                   VALUES(?,'Fictional credential',?,?,'Fictional authority','Demo Clinic','Phone','demo',
                          'Bengaluru','English, Hindi, Tamil','Isolated fictional provider.',?,0,1)""",
                   (doctor, specialty, f"FICTIONAL-{index}", 6 + index))
    cases = {}
    for doctor, profile, state, date in ((d, p, "accepted", old + DAY), (skin, p, "accepted", start - 71 * DAY),
                                         (heart, p, "closed", start - 230 * DAY), (d, f, "accepted", start - 95 * DAY),
                                         (d, dependent, "accepted", start - 45 * DAY)):
        key = identifier()
        cases[doctor, profile] = key
        db.execute("INSERT INTO care_requests VALUES(?,?,?,'Fictional chart review',?,?,?)",
                   (key, profile, doctor, state, SCOPES if state != "closed" else "[]", date))
        db.execute("INSERT INTO case_events(care,event,actor,note,created) VALUES(?,'accepted',?,'Fictional acceptance',?)",
                   (key, doctor, date + 900))
        if state == "closed":
            db.execute("INSERT INTO case_events(care,event,actor,note,created) VALUES(?,'closed',?,'Fictional closure',?)",
                       (key, doctor, start - 180 * DAY))
    case = cases[d, p]
    for owner, profile, kind, title, note, state, days in (
        (p, p, "history", "Migraine history", "Patient reports previous episodes. Review during scheduled visits.", "current", 280),
        (p, p, "history", "Seasonal rhinitis", "Patient-reported recurring nasal symptoms.", "current", 184),
        (p, p, "history", "Prior ankle sprain", "Patient reports that ankle discomfort resolved.", "resolved", 155),
        (p, p, "medication", "Saline nasal spray", "Reported by the patient at the most recent review.", "current", 33),
        (p, p, "medication", "Prior recorded seasonal medicine", "Historical chart item. Use is no longer recorded.", "historical", 224),
        (f, f, "history", "Family profile walking review", "Recorded on Dev's profile only.", "historical", 85),
        (p, dependent, "history", "Child wellness review", "Recorded on Asha's profile only.", "historical", 44),
    ):
        timestamp = start - days * DAY
        db.execute("INSERT INTO records(id,patient,kind,payload,profile,created,updated) VALUES(?,?,?,?,?,?,?)",
                   (identifier(), owner, kind, json.dumps({"title": title, "note": note, "state": state}),
                    profile, timestamp, timestamp))
    db.execute("""INSERT INTO memory_notes(id,profile,actor,body,created,updated,category,state)
                  VALUES(?,?,?,'I noticed fatigue after several late working days.',?,?,'observation','unconfirmed')""",
               (identifier(), p, p, start - 9 * DAY, start - 8 * DAY))
    for month in range(12):
        day = old + month * 31 * DAY
        for kind, value, unit in (("weight", f"{63.5 + .1 * month:.1f}", "kg"),
                                  ("systolic_pressure", str(118 + month % 4), "mmHg")):
            db.execute("""INSERT INTO tracked_health VALUES(?,?,?,?,?,?,?,'Fictional patient measurement')""",
                       (identifier(), p, p, kind, value, unit, day))
        if month in (2, 7, 10):
            intake = identifier()
            db.execute("INSERT INTO symptom_intakes VALUES(?,?,'Fictional intermittent headache','2 days',3,0,?)",
                       (intake, p, day))
            db.execute("INSERT INTO intake_answers VALUES(?,'Onset','After a late work shift',?)", (intake, day))
        if month in (1, 4, 7, 10):
            add_report(db, p, p, f"Fictional lab panel {month + 1:02}.pdf", REPORT_LINES, day)
    add_report(db, p, p, "Fictional clinician-authored prescription.pdf",
               ("FICTIONAL PRESCRIPTION", "Author: Dr. Aarav Iyer, Demo Clinic",
                "Medicine: Examplemed; Strength: 10 mg", "Simulation only. This fictional item has no treatment use."),
               start - 21 * DAY)
    for offset, status in ((-330, "completed"), (-250, "completed"), (-160, "cancelled"), (-60, "completed"),
                           (3, "booked"), (8, None)):
        slot, time = identifier(), start + offset * DAY
        db.execute("INSERT INTO consultation_slots VALUES(?,?,?,?,'phone',?)", (slot, d, time, time + 1800, int(status is None)))
        if status:
            db.execute("INSERT INTO booked_visits VALUES(?,?,?,?,?)",
                       (identifier(), case, slot, status, min(start, time + 1800)))
    for index, (kind, body, days, state) in enumerate((
        ("summary", "Fictional clinician documented the recorded migraine history and reviewed the activity diary.", 60, "approved"),
        ("care_plan", "Bring the activity diary and the latest reviewed report to the fictional follow-up.", 18, "approved"),
        ("followup", "Review the fictional sleep and activity notes at the next visit.", 2, "draft"),
    )):
        draft = identifier()
        created = start - days * DAY
        due = start + (index + 2) * DAY
        db.execute("""INSERT INTO clinical_drafts(id,care,kind,body,origin,due,created)
                      VALUES(?,?,?,?,'fictional_clinician',?,?)""", (draft, case, kind, body, due, created))
        db.execute("UPDATE draft_history SET created=? WHERE draft=?", (created, draft))
        if state == "approved":
            db.execute("""UPDATE clinical_drafts SET revision=2,state='approved',approved_at=?,acknowledgement=?,
                          review_note='Corrected and approved by the fictional clinician.' WHERE id=?""",
                       (created + DAY, created + 2 * DAY if index == 0 else None, draft))
            db.execute("UPDATE draft_history SET created=? WHERE draft=? AND revision=2", (created + DAY, draft))
            db.execute("""INSERT INTO care_tasks(id,profile,care,draft,kind,title,due,notified,outcome,reported,created)
                          VALUES(?,?,?,?,'follow_up',?,?,?,?,?,?)""",
                       (identifier(), p, case, draft, body, due if index else created + 4 * DAY,
                        int(index == 0), "done" if index == 0 else None, created + 4 * DAY if index == 0 else None, created))
    for offset, label in ((-43, "Prepare the activity diary"), (2, "Open the reviewed fictional report")):
        db.execute("INSERT INTO reminders VALUES(?,?,?,?,?,?)",
                   (identifier(), p, label, start + offset * DAY, int(offset < 0), int(offset < 0)))
    for recipient, body, page in ((p, "Your fictional appointment is in the calendar.", "appointments"),
                                  (d, "There is a new fictional activity summary to review.", "clinical-drafts"),
                                  (f, "A fictional record has been shared with your caregiver.", "family")):
        db.execute("INSERT INTO notifications VALUES(?,?,?,?,?,0)", (identifier(), recipient, body, page, start - DAY))
    for account, question, answer in ((p, "How can I see my lab reports?", "Open Medical records to see your saved reports."),
                                      (d, "Where are my approved drafts?", "Open Clinical drafts in the doctor workspace.")):
        conversation = identifier()
        db.execute("INSERT INTO conversations(id,owner,title,updated,revision) VALUES(?,?,?,?,1)",
                   (conversation, "user:" + account, question, start - 5 * DAY))
        db.executemany("INSERT INTO messages(conversation,role,text) VALUES(?,?,?)",
                       [(conversation, "user", question), (conversation, "assistant", answer)])
    for actor, name in ((admin, "fictional_clinic_provisioned"), (d, "fictional_draft_reviewed"), (p, "fictional_appointment_booked")):
        db.execute("INSERT INTO audit_events(actor,event,target,created) VALUES(?,?,?,?)",
                   (actor, name, case, start - 2 * DAY))


def provision():
    config.validate()
    if not config.FICTIONAL_DEMO or config.DB.resolve() != config.DEMO_DATABASE.resolve():
        raise ValueError("Use the dedicated fictional clinic database with the demo flag enabled.")
    if config.DB.is_file() and config.DB.stat().st_size:
        with readonly(config.DB, immutable=False) as check:
            confirmed = check.execute("SELECT 1 FROM sqlite_schema WHERE name='fictional_clinic_v051'").fetchone()
            if not confirmed and check.execute("SELECT 1 FROM sqlite_schema WHERE name='users'").fetchone():
                if check.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                    raise ValueError("The demo path contains an existing application database. Its records were preserved.")
    initialize()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS fictional_clinic_v051(seed INTEGER PRIMARY KEY CHECK(seed=1))")
        if db.execute("SELECT 1 FROM fictional_clinic_v051").fetchone():
            return False
        if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            raise ValueError("The fictional clinic needs an empty database.")
        people = {}
        for key, name, role in IDENTITIES:
            email = f"demo.{key}@ezcare.test"
            uid = people[key] = identifier()
            db.execute("INSERT INTO users(id,email,password,role,name,demo) VALUES(?,?,?,?,?,1)",
                       (uid, email, password_hash(email), role, name))
        clinic(db, people, int(datetime.now(UTC).replace(hour=9, minute=30, second=0, microsecond=0).timestamp()))
        db.execute("INSERT INTO fictional_clinic_v051 VALUES(1)")
        return True


if __name__ == "__main__":
    print("Seeded the isolated fictional clinic." if provision() else "The isolated fictional clinic already exists.")
