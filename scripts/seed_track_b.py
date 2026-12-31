"""Provision the local, fictional V0.4.1 clinic using existing workspace tables."""
import argparse
import getpass
import hashlib
import json
import os
import secrets
from io import BytesIO
from time import time

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backend import config
from backend.api.reports import render
from backend.auth.session import password_hash, verify_password
from backend.database import connect, identifier, initialize
from backend.services.documents.contracts import Extraction, Line, Page

IDENTITIES = (("patient", "Ananya Subramanian"), ("doctor", "Dr. Priya Raman"))
REPORT_LINES = (
    "FICTIONAL LAB REPORT",
    "Test             Result     Unit       Reference range",
    "Glucose          93         mg/dL      70-100",
    "Haemoglobin      13.2       g/dL       12-16",
)


def report_pdf(lines=REPORT_LINES):
    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Courier")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    stream = DecodedStreamObject()
    stream.set_data(("BT /F1 12 Tf 54 730 Td " + " 0 -24 Td ".join(
        "(" + line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj"
        for line in lines) + " ET").encode("ascii"))
    page[NameObject("/Contents")] = stream
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def insert_workspace(db, patient, doctor, when):
    patient_name, doctor_name = IDENTITIES[0][1], IDENTITIES[1][1]
    case, draft, released = identifier(), identifier(), identifier()
    db.execute("""INSERT INTO health_profiles(id,owner,name,relationship,year_of_birth,allergies,preferred_doctor)
                  VALUES(?,?,?,'self',1986,'Patient reports sensitivity to adhesive tape.',?)""",
               (patient, patient, patient_name, doctor))
    db.execute("""INSERT INTO professional_profiles(doctor,specialty,affiliation,location,languages,preferences,status,listed)
                  VALUES(?,'general_medicine','Marudham Family Clinic','Chennai','Tamil, English',
                         'Fictional in-app phone consultations','demo',1)""", (doctor,))
    db.execute("INSERT INTO consents(patient,scope,grantee,granted) VALUES(?,'records','self',1)", (patient,))
    db.execute("""INSERT INTO care_requests(id,profile,doctor,reason,state,scopes,created)
                  VALUES(?,?,?,'Review recent lab results and the patient’s activity diary.','accepted',?,?)""",
               (case, patient, doctor, '["history","medication","reports","tracking","intake"]', when - 21 * 86400))
    for kind, title, note in (
        ("history", "Routine wellness review", "Prior visit discussed sleep and walking habits."),
        ("history", "Contact sensitivity", "Reports skin irritation from adhesive tape."),
        ("medication", "Saline nasal spray", "Existing over-the-counter item recorded by the patient."),
    ):
        db.execute("INSERT INTO records(id,patient,kind,payload,profile) VALUES(?,?,?,?,?)",
                   (identifier(), patient, kind, json.dumps({"title": title, "note": note}), patient))
    for offset, status in ((-14, "completed"), (2, "booked"), (3, None)):
        slot, start = identifier(), when + offset * 86400
        db.execute("INSERT INTO consultation_slots VALUES(?,?,?,?,'phone',?)", (slot, doctor, start, start + 1800, not status))
        if status:
            db.execute("INSERT INTO booked_visits(id,care,slot,status,updated) VALUES(?,?,?,?,?)",
                       (identifier(), case, slot, status, min(when, start + 1800)))
    db.executemany("""INSERT INTO case_events(care,event,actor,note,created) VALUES(?,?,?,?,?)""", [
        (case, "accepted", doctor, "Clinic accepted the fictional consultation.", when - 20 * 86400),
        (case, "completed", doctor, "Reviewed the activity diary and planned a lab review.", when - 14 * 86400),
    ])
    for days, value in ((12, "63.2"), (5, "63.4"), (1, "63.1")):
        db.execute("""INSERT INTO tracked_health(id,profile,actor,kind,value,unit,observed,note)
                      VALUES(?,?,?,'weight',?,'kg',?,'Patient-entered weight.')""",
                   (identifier(), patient, patient, value, when - days * 86400))
    contents = report_pdf()
    extraction = render(Extraction(sha256=hashlib.sha256(contents).hexdigest(), pages=(
        Page(number=1, method="embedded_pdf_text", lines=tuple(Line(text=text) for text in REPORT_LINES)),
    )))
    report = identifier()
    db.execute("""INSERT INTO reports(id,patient,profile,label,extraction,saved,created)
                  VALUES(?,?,?,'Fictional routine lab panel.pdf',?,1,?)""",
               (report, patient, patient, json.dumps(extraction), when - 6 * 86400))
    db.execute("INSERT INTO report_files VALUES(?,'application/pdf',?)", (report, contents))
    db.execute("""INSERT INTO clinical_drafts(id,care,kind,body,origin,state,due,approved_at)
                  VALUES(?,?,'followup','Bring the activity diary to the next fictional review.','fictional_demo','approved',?,?)""",
               (released, case, when + 2 * 86400, when - 2 * 86400))
    db.execute("""INSERT INTO clinical_drafts(id,care,kind,body,origin)
                  VALUES(?,?,'summary','Draft note: the patient shared a routine lab panel and three weight entries.','fictional_demo')""",
               (draft, case))
    db.execute("""INSERT INTO care_tasks(id,profile,care,draft,kind,title,due)
                  VALUES(?,?,?,?,'follow_up','Bring the activity diary to the next review',?)""",
               (identifier(), patient, case, released, when + 2 * 86400))
    db.execute("INSERT INTO reminders(id,profile,title,due) VALUES(?,?,?,?)",
               (identifier(), patient, "Review your recorded medication list before the appointment", when + 86400))
    db.executemany("INSERT INTO notifications(id,recipient,body,page) VALUES(?,?,?,?)", [
        (identifier(), patient, f"{doctor_name} shared a follow-up note for the upcoming fictional review.", "care-plans"),
        (identifier(), doctor, f"{patient_name} shared a reviewed fictional lab report.", "shared-reports"),
    ])
    for account, question, answer in (
        (patient, "Where can I see my upcoming visit?", "Your in-app visits are under Appointments."),
        (doctor, "Where are the reports shared for the consultation?", "Open Medical records and select the consultation."),
    ):
        conversation = identifier()
        db.execute("INSERT INTO conversations(id,owner,title,revision,updated) VALUES(?,?,?,1,?)",
                   (conversation, f"user:{account}", "Fictional onboarding conversation", when - 86400))
        db.executemany("INSERT INTO messages(conversation,role,text) VALUES(?,?,?)",
                       [(conversation, "user", question), (conversation, "assistant", answer)])


def provision(ask_for_passwords=False):
    if not config.LOCAL_DEVELOPMENT:
        raise ValueError("Enable EZCARE_LOCAL_DEVELOPMENT for this loopback-only fixture.")
    initialize()
    path = config.DATA / "track-b-credentials.json"
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        emails = config.TRACK_B_ACCOUNTS
        existing = db.execute("SELECT email,password FROM users WHERE email IN (?,?)", emails).fetchall()
        if existing:
            if len(existing) == 2 and path.is_file():
                credentials = json.loads(path.read_text(encoding="utf-8"))
                if all(verify_password(credentials.get(row["email"], ""), row["password"]) for row in existing):
                    return path
            raise ValueError("An account already uses a Track B email. The existing records were preserved.")
        credentials = (json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
            email: getpass.getpass(f"Password for {email}: ") if ask_for_passwords else secrets.token_urlsafe(24)
            for email in emails
        })
        if set(credentials) != set(emails) or any(not isinstance(value, str) or not 12 <= len(value) <= 128
                                                 for value in credentials.values()):
            raise ValueError("Use a password of 12 to 128 characters for each Track B account.")
        ids = [identifier() for _ in emails]
        db.executemany("INSERT INTO users(id,email,password,role,name,demo) VALUES(?,?,?,?,?,1)", [
            (key, email, password_hash(credentials[email]), role, name)
            for key, email, (role, name) in zip(ids, emails, IDENTITIES, strict=True)
        ])
        insert_workspace(db, *ids, int(time()))
        if not path.is_file():
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as output:
                json.dump(credentials, output, indent=2)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt-passwords", action="store_true")
    print("Local Track B credential file:", provision(parser.parse_args().prompt_passwords))
