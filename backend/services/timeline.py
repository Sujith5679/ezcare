"""Assemble an authorized timeline from the source records at read time."""
import json


def timeline(db, profile, scopes, *, own_notes=False, care=None):
    events = []
    key = profile["id"]

    def add(source, ident, date, category, title, text, origin, state="unspecified", author=None, note_category=None):
        events.append({"source":source,"id":ident,"timestamp":date,"category":category,
                       "title":title,"text":text,"origin":origin,"profile":key,"owner":profile["owner"],
                       "state":state,"author":author,"note_category":note_category,
                       "consent_scope":category if care else "profile_access"})

    for row in db.execute("""SELECT id,kind,payload,created,updated FROM records WHERE coalesce(profile,patient)=?
                            ORDER BY rowid DESC LIMIT 100""", (key,)):
        if row["kind"] in scopes:
            payload = json.loads(row["payload"])
            add("record",row["id"],row["updated"] or row["created"],row["kind"],payload.get("title","Record"),
                payload.get("note",""),"user_reported",payload.get("state","unspecified"))
    if "history" in scopes:
        for field,label in (("allergies","Reported allergies"),("surgical_history","Surgical history"),("family_history","Family medical history")):
            if profile[field]:
                add("profile",key+":"+field,profile["revised_at"] or profile["created"],"history",label,profile[field],"user_reported")
    if "reports" in scopes:
        for row in db.execute("""SELECT id,label,created,corrections FROM reports WHERE coalesce(profile,patient)=? AND saved=1
                              ORDER BY created DESC LIMIT 35""", (key,)):
            adjusted = bool(json.loads(row["corrections"]))
            add("report",row["id"],row["created"],"reports",row["label"],"",
                "user_corrected_extraction" if adjusted else "user_reviewed_extraction")
    if "tracking" in scopes:
        for row in db.execute("SELECT * FROM tracked_health WHERE profile=? ORDER BY observed DESC LIMIT 60", (key,)):
            add("measurement",row["id"],row["observed"],"tracking",row["kind"],
                f'{row["value"]} {row["unit"]}' + (f' · {row["note"]}' if row["note"] else ""),"user_reported")
    if "intake" in scopes:
        for row in db.execute("SELECT * FROM symptom_intakes WHERE profile=? ORDER BY created DESC LIMIT 25", (key,)):
            add("intake",row["id"],row["created"],"intake","Symptom intake",
                f'{row["description"]} · {row["duration"]} · {row["severity"]}/10',"user_reported")
    if own_notes or care:
        private = "" if own_notes else "AND c.id=?"
        parameters = (key,) if own_notes else (key,care)
        for row in db.execute(f"""SELECT d.id,d.kind,d.body,d.approved_at FROM clinical_drafts d JOIN care_requests c ON c.id=d.care
            WHERE c.profile=? AND d.state='approved' {private} ORDER BY approved_at DESC LIMIT 35""", parameters):
            add("approved_draft",row["id"],row["approved_at"],"care",row["kind"],row["body"],"clinician_reviewed","approved")
        for row in db.execute(f"""SELECT c.id,c.created,c.state FROM care_requests c WHERE c.profile=? {private}
            ORDER BY c.created DESC LIMIT 35""", parameters):
            add("consultation",row["id"],row["created"],"care","Consultation",row["state"],"workspace_activity")
    if "tracking" in scopes and (own_notes or care):
        for row in db.execute("""SELECT id,title,outcome,reported,due FROM care_tasks
            WHERE profile=? AND outcome IS NOT NULL AND (? IS NULL OR care IS NULL OR care=?)
            ORDER BY coalesce(reported,due) DESC LIMIT 60""", (key,care,care)):
            add("care_task",row["id"],row["reported"] or row["due"],"tracking",row["title"],row["outcome"],
                "workspace_activity" if row["reported"] is None else "user_reported")
    if own_notes:
        for row in db.execute("SELECT * FROM memory_notes WHERE profile=? ORDER BY updated DESC LIMIT 50", (key,)):
            note_scope = "medication" if row["category"] == "medication" else "history"
            if note_scope in scopes:
                add("memory_note",row["id"],row["updated"],note_scope,"Personal note",row["body"],
                    "user_reported",row["state"],row["actor"],row["category"])
    return sorted(events,key=lambda row: (row["timestamp"] or 0,row["id"]),reverse=True)[:150]
