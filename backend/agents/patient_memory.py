"""Select bounded, attributable facts from an authorized profile's source records."""
import re
from datetime import UTC, datetime

from fastapi import HTTPException

from ..database import connect
from ..rag.retrieval import clinical_terms
from ..services.timeline import timeline
from ..services.record_access import report_stamp
from ..services.workspace import SCOPES, subject
from .care_cards import card, table

REQUESTS = (
    ("profile", re.compile(r"\b(?:show (?:me )?my (?:health|patient) profile|what is recorded in my (?:health|patient) profile)\b", re.I)),
    ("history", re.compile(r"\b(?:what (?:health problems|conditions|health issues|allergies) "
                           r"(?:am i facing|have i been facing recently|do i have|are recorded)|"
                           r"(?:my|their) (?:conditions|allergies|medical history|health concerns)|what do you remember about my health)\b", re.I)),
    ("medication", re.compile(r"\b(?:what (?:medications?|medicines?) (?:am i|are they) (?:currently )?taking|"
                              r"(?:my|their) (?:current|past|historical) (?:medications?|medicines?))\b", re.I)),
    ("tracking", re.compile(r"\b(?:how has my health changed|how have my (?:measurements|readings) changed)\b", re.I)),
    ("reports", re.compile(r"\bwhat did (?:my|the) (?:previous|last|latest) (?:blood test|lab (?:test|report)|report) show\b", re.I)),
    ("care", re.compile(r"\b(?:what did my doctor (?:document|approve)|my (?:approved|doctor.approved) care plans?)\b", re.I)),
    ("consultations", re.compile(r"\b(?:my (?:past|previous|recent) consultations|(?:show|list) my consultations)\b", re.I)),
    ("tasks", re.compile(r"\b(?:my (?:pending |upcoming |active )?(?:reminders|follow.ups)|what (?:reminders|follow.ups) do i have)\b", re.I)),
    ("notifications", re.compile(r"\b(?:my (?:unread |recent )?notifications|do i have (?:any )?(?:unread )?notifications)\b", re.I)),
    ("schedule", re.compile(r"\b(?:when is my next (?:appointment|visit|consultation)|"
                             r"what time is my next (?:appointment|visit))\b", re.I)),
)

CLINICAL_MEMORY = {"history", "medication", "reports", "tracking"}
FOLLOWUP_QUESTION = {
    "en": "What symptom or change is most concerning to you right now?",
    "hi": "अभी कौन-सा लक्षण या बदलाव आपको सबसे अधिक चिंता में डाल रहा है?",
    "ta": "இப்போது எந்த அறிகுறி அல்லது மாற்றம் உங்களுக்கு மிகவும் கவலையளிக்கிறது?",
}


def day(timestamp):
    return datetime.fromtimestamp(timestamp, UTC).strftime("%d %b %Y") if timestamp else "Date unavailable"


def pretty(value):
    return value.replace("_", " ")


def response(text, actor, selected, previous, *, requested=None, relevant=()):
    if actor.role != "patient":
        return None
    category = requested or next((name for name, pattern in REQUESTS if pattern.search(text)), None)
    if not category and previous.get("memory") == "medication" and re.fullmatch(r"(?:and )?(?:past ones|historical ones|previous ones)[?.!]*", text, re.I):
        category = "medication"
    if not category:
        return None
    with connect() as db:
        db.execute("BEGIN")
        try:
            profile = subject(db, actor, selected)
        except HTTPException as error:
            message = ("Enable local record consent in the profile settings to use saved health information."
                       if error.status_code == 403 else "Choose an accessible profile before reviewing its records.")
            return {"kind": "private_health", "text": message, "cards": [], "_context": {}}
        key = profile["id"]
        owner = profile["owner"] == actor.id
        cards = []
        if category == "profile":
            fields = [["Name", profile["name"]], ["Year of birth", profile["year_of_birth"]],
                      ["Reported allergies", profile["allergies"]], ["Family medical history", profile["family_history"]],
                      ["Surgical history", profile["surgical_history"]]]
            return reply(f"These are the details recorded for {profile['name']}, updated on "
                         f"{day(profile['revised_at'] or profile['created'])}.",
                         [table("Patient-reported profile", ["Field", "Recorded value"], fields, href="#health-profile")], key, category)
        if category == "tasks" and owner:
            rows = db.execute("""SELECT title,due,coalesce(outcome,'scheduled') AS state FROM care_tasks WHERE profile=?
                UNION ALL SELECT title,due,CASE completed WHEN 1 THEN 'done' ELSE 'scheduled' END FROM reminders WHERE profile=?
                ORDER BY due DESC LIMIT 8""", (key, key)).fetchall()
            if rows:
                return reply("Here are the follow-ups and reminders recorded for this profile.", [table(
                    "Local tasks", ["Task", "Due", "State"], [[r["title"], day(r["due"]), r["state"]] for r in rows],
                    href="#care-plans")], key, category)
        elif category == "notifications" and key == actor.id:
            unread = bool(re.search(r"\bunread\b", text, re.I))
            rows = db.execute("""SELECT body,created,read FROM notifications WHERE recipient=? AND (?=0 OR read=0)
                                 ORDER BY created DESC LIMIT 8""", (actor.id, unread)).fetchall()
            if rows:
                return reply("Here are the local notifications for your account.", [table("Account notifications",
                    ["Notification", "Date", "State"], [[r["body"], day(r["created"]), "read" if r["read"] else "unread"] for r in rows],
                    href="#notifications")], key, category)
        elif category == "reports":
            from ..api.reports import details

            lab = bool(re.search(r"\b(?:blood test|lab)\b", text, re.I))
            for record in db.execute("""SELECT * FROM reports WHERE coalesce(profile,patient)=? AND saved=1
                                        ORDER BY created DESC,id LIMIT 15""", (key,)):
                report_stamp(db, record["id"])
                document = details(record)
                if lab and not document["findings"]:
                    continue
                corrections = document["corrections"]
                cards.append(table(record["label"], ["Test", "Value", "Unit", "Printed range"], [
                    [corrections.get(f"{index}.{field}", (finding.get(field) or {}).get("text"))
                     for field in ("test_name", "value", "unit", "reference_range")]
                    for index, finding in enumerate(document["findings"][:12])
                ], href="#reports") if document["findings"] else card(
                    record["label"], "Review the saved transcription and original in Medical records.", href="#reports"))
                answer = f"The latest reviewed report for this profile is {record['label']}, saved on {day(record['created'])}."
                return reply(answer, cards, key, category, document=record["id"], document_pages=len(document["pages"]))
        elif category == "schedule" and owner:
            booking = db.execute("""SELECT s.starts,u.name FROM booked_visits b JOIN consultation_slots s ON s.id=b.slot
                JOIN care_requests c ON c.id=b.care JOIN users u ON u.id=c.doctor
                WHERE c.profile=? AND b.status='booked' AND s.starts>unixepoch() ORDER BY s.starts LIMIT 1""", (key,)).fetchone()
            if booking:
                starts = datetime.fromtimestamp(booking["starts"], UTC)
                answer = f"The next booked visit is with {booking['name']} on {day(booking['starts'])} at {starts:%H:%M} UTC."
                return reply(answer, [card("Manage this visit", href="#appointments")], key, category)
        else:
            scoped = {"history": {"history", "intake"}, "medication": {"medication"}, "tracking": {"tracking"}}
            events = timeline(db, profile, scoped.get(category, SCOPES), own_notes=owner)
            if category == "care":
                events = [item for item in events if item["source"] == "approved_draft"]
            elif category == "consultations":
                events = [item for item in events if item["source"] == "consultation"]
            elif category == "history":
                events = [item for item in events if item["category"] in {"history", "intake"}]
                if relevant:
                    words = {word for value in relevant for word in re.findall(r"[^\W\d_]{4,}", value.casefold())
                             if word not in {"have", "with", "since", "when", "what", "feel", "this", "that"}}
                    events = [item for item in events if words.intersection(re.findall(
                        r"[^\W\d_]{4,}", f"{item['title']} {item['text']}".casefold()))]
            else:
                events = [item for item in events if item["category"] == category]
            if category == "medication":
                historical = bool(re.search(r"\b(?:historical|past|previous)\b", text, re.I))
                if historical:
                    events = [item for item in events if item.get("state") in {"historical", "resolved"}]
                else:
                    events = [item for item in events if item.get("state") not in {"historical", "resolved"}]
            if events:
                rows = events[:8]
                if category == "tracking":
                    from .care_chat import requested_kind, trend_cards

                    readings = [dict(row) for row in db.execute("""SELECT kind,value,unit,observed,note
                        FROM tracked_health WHERE profile=? ORDER BY observed DESC LIMIT 40""", (key,))]
                    return reply("Here are the measurements recorded for this profile. Trends compare entries with the same unit.",
                                 trend_cards(readings, requested_kind(text)), key, category)
                names = ", ".join(item["title"] for item in rows[:3])
                answer = {
                    "history": "The profile contains the following recorded history",
                    "medication": "The profile contains the following medication records",
                    "care": "The clinician-approved items on file are",
                    "consultations": "The profile contains the following consultation records",
                }[category]
                cards.append(table("Where this information came from", ["Record", "Details", "Provenance", "State", "Date"], [
                    [item["title"], item["text"][:300], pretty(item["origin"]), pretty(item.get("state") or "unspecified"),
                     day(item["timestamp"])] for item in rows
                ], href="#timeline"))
                return reply(f"{answer}: {names}.", cards, key, category)
    label = {"history": "health history", "medication": "matching medication records", "tracking": "measurements",
             "reports": "reviewed reports", "care": "clinician-approved care plans", "schedule": "upcoming confirmed appointments",
             "consultations": "consultation records", "tasks": "follow-ups or reminders", "notifications": "matching account notifications"}[category]
    return reply(f"I couldn’t find {label} for this profile. Would you like to open the workspace and review what’s recorded?",
                 [card("Open health timeline", href="#timeline")], key, category)


def reply(text, cards, profile, category, **context):
    return {"kind": "private_health", "text": text, "cards": cards, "_profile_access": profile,
            "_context": {"profile": profile, "memory": category, **context}}


def follow_up(actor, selected, previous, language):
    """Continue a chart discussion after confirming the same authorized profile."""
    category = previous.get("memory")
    if actor.role != "patient" or category not in CLINICAL_MEMORY or not selected or selected != previous.get("profile"):
        return None
    with connect() as db:
        db.execute("BEGIN")
        try:
            profile = subject(db, actor, selected)["id"]
        except HTTPException:
            return None
    return reply(FOLLOWUP_QUESTION[language], [], profile, category)


def report_history(actor, selected, report, question, labels):
    """Read related entries only when the owner asks to relate their report to history."""
    if actor.role != "patient" or not selected or not labels:
        return []
    if not re.search(r"\b(?:my (?:health |medical )?history|my (?:recorded |existing )?conditions?|"
                     r"(?:earlier|previous) (?:symptoms?|health problems?))\b", question, re.I):
        return []
    aliases = {"egfr": {"kidney", "renal", "filtration"}, "gfr": {"kidney", "renal", "filtration"},
               "hba1c": {"diabetes", "glucose"}, "a1c": {"diabetes", "glucose"}}
    label_terms = clinical_terms(" ".join(labels[:4]))
    wanted = label_terms | set().union(*(aliases.get(term, set()) for term in label_terms))
    if not wanted:
        return []
    with connect() as db:
        db.execute("BEGIN")
        try:
            profile = subject(db, actor, selected, owner=True)
        except HTTPException:
            return []
        if not db.execute("SELECT 1 FROM reports WHERE id=? AND coalesce(profile,patient)=?", (report, profile["id"])).fetchone():
            return []
        items = timeline(db, profile, {"history", "intake"}, own_notes=True)
        return [[item["title"], pretty(item["origin"]), pretty(item.get("state") or "unspecified"), day(item["timestamp"])]
                for item in items if wanted & clinical_terms(f"{item['title']} {item['text']}")][:3]


def medication_context(actor, selected):
    """Use only current medicines and reported allergies on a reauthorized profile."""
    if actor.role != "patient":
        return []
    with connect() as db:
        db.execute("BEGIN")
        try:
            owner = subject(db, actor, selected)
        except HTTPException:
            return []
        events = timeline(db, owner, {"medication"}, own_notes=owner["owner"] == actor.id)
        values = [{"type": "medication", "label": item["title"][:96], "date": day(item["timestamp"])}
                  for item in events if item["category"] == "medication" and item.get("state") not in {"historical", "resolved"}]
        if owner["allergies"]:
            values.insert(0, {"type": "allergy", "label": owner["allergies"][:100]})
        from ezcare_gateway.privacy import mask
        return [{**item, "label": mask(item["label"], names=(owner["name"],))} for item in values[:4]]
