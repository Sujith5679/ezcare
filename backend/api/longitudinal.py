import json
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from ..auth.session import require, verify_password
from ..database import connect, identifier
from ..services.operations import audit
from ..services.timeline import timeline
from ..services.workspace import SCOPES, confirmed, fail, link, notify, now, subject, timestamp
from .workspace import Confirm, Input, Measurement

router = APIRouter(prefix="/workspace/profiles")
monitoring = APIRouter(prefix="/care")


class Note(Input):
    body: str = Field(min_length=1,max_length=1200)
    category: Literal["observation", "condition", "allergy", "medication", "symptom"] = "observation"
    state: Literal["unspecified", "current", "historical", "resolved", "unconfirmed"] = "unspecified"


class Task(Input):
    title: str = Field(min_length=1,max_length=100)
    due: datetime
    kind: Literal["goal","check_in","medication","follow_up"]
    repeat: Literal["once","daily","weekly"] = "once"


class SchedulePreferences(Confirm):
    enabled: bool
    quiet_start: int = Field(ge=0,le=23)
    quiet_end: int = Field(ge=0,le=23)


class Outcome(Confirm):
    outcome: Literal["done","missed","worse"]


class Purge(Confirm):
    password: str = Field(min_length=1,max_length=128)


@router.get("/{profile}/timeline")
def read_timeline(profile: str, request: Request):
    actor = require(request,"patient")
    with connect() as db:
        view = subject(db,actor,profile)
        return timeline(db,view,SCOPES,own_notes=view["owner"]==actor.id)


@router.post("/{profile}/timeline/notes",status_code=201)
def add_note(profile: str, payload: Note, request: Request):
    actor = require(request,"patient")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        view = subject(db,actor,profile,owner=True)
        key = identifier()
        db.execute("INSERT INTO memory_notes(id,profile,actor,body,category,state) VALUES(?,?,?,?,?,?)",
                   (key,view["id"],actor.id,payload.body,payload.category,payload.state))
    return {"id":key}


@router.put("/{profile}/timeline/notes/{note}",status_code=204)
def edit_note(profile: str, note: str, payload: Note, request: Request):
    actor = require(request,"patient")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        view = subject(db,actor,profile,owner=True)
        values = payload.model_dump(exclude_unset=True)
        if not db.execute("""UPDATE memory_notes SET body=?,category=coalesce(?,category),
                             state=coalesce(?,state),updated=unixepoch() WHERE id=? AND profile=?""",
                          (payload.body,values.get("category"),values.get("state"),note,view["id"])).rowcount:
            fail(404,"Personal note not found.")


@router.delete("/{profile}/timeline/notes/{note}",status_code=204)
def remove_note(profile: str, note: str, request: Request):
    actor = require(request,"patient")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        view = subject(db,actor,profile,owner=True,records=False)
        if not db.execute("DELETE FROM memory_notes WHERE id=? AND profile=?", (note,view["id"])).rowcount:
            fail(404,"Personal note not found.")


@router.put("/{profile}/tracking/{entry}",status_code=204)
def edit_measurement(profile: str, entry: str, payload: Measurement, request: Request):
    actor = require(request,"patient")
    observed = timestamp(payload.observed)
    if observed > now()+300:
        fail(422,"Enter a measurement already taken.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        view = subject(db,actor,profile,write=True)
        if not db.execute("UPDATE tracked_health SET kind=?,value=?,unit=?,observed=?,note=? WHERE profile=? AND id=?",
                          (payload.kind,payload.value,payload.unit,observed,payload.note,view["id"],entry)).rowcount:
            fail(404,"Measurement not found.")


@router.delete("/{profile}/tracking/{entry}",status_code=204)
def remove_measurement(profile: str, entry: str, request: Request):
    actor = require(request,"patient")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        view = subject(db,actor,profile,write=True)
        if not db.execute("DELETE FROM tracked_health WHERE id=? AND profile=?", (entry,view["id"])).rowcount:
            fail(404,"Measurement not found.")


@router.get("/{profile}/tasks")
def tasks(profile: str, request: Request):
    actor = require(request,"patient")
    with connect() as db:
        view = subject(db,actor,profile,owner=True)
        return [dict(row) for row in db.execute("SELECT * FROM care_tasks WHERE profile=? ORDER BY due DESC LIMIT 150", (view["id"],))]


@router.post("/{profile}/tasks",status_code=201)
def add_task(profile: str, payload: Task, request: Request):
    actor = require(request,"patient")
    due = timestamp(payload.due)
    if due <= now():
        fail(422,"Choose a future time.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        view = subject(db,actor,profile,owner=True)
        key = identifier()
        db.execute("INSERT INTO care_tasks(id,profile,kind,title,due) VALUES(?,?,?,?,?)",
                   (key,view["id"],payload.kind,payload.title,due))
        if payload.repeat!="once":
            interval=86400 if payload.repeat=="daily" else 604800
            db.execute("INSERT INTO recurring_care_tasks VALUES(?,?,?,?,?,?)",
                       (key,view["id"],payload.title,payload.kind,interval,due+interval))
    return {"id":key}


@router.get("/{profile}/recurring")
def recurring(profile: str, request: Request):
    actor=require(request,"patient")
    with connect() as db:
        view=subject(db,actor,profile,owner=True)
        return [dict(row) for row in db.execute(
            "SELECT * FROM recurring_care_tasks WHERE profile=? ORDER BY next_due LIMIT 50",(view["id"],))]


@router.put("/{profile}/recurring/{series}/cancel",status_code=204)
def stop_series(profile: str, series: str, payload: Confirm, request: Request):
    actor=require(request,"patient")
    confirmed(payload.confirmed)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        view=subject(db,actor,profile,owner=True,records=False)
        if not db.execute("DELETE FROM recurring_care_tasks WHERE id=? AND profile=?",(series,view["id"])).rowcount:
            fail(404,"Recurring schedule not found.")


@router.get("/{profile}/notification-preferences")
def schedule_preferences(profile: str, request: Request):
    actor=require(request,"patient")
    with connect() as db:
        subject(db,actor,profile,owner=True,records=False)
        row=db.execute("SELECT enabled,quiet_start,quiet_end FROM scheduling_preferences WHERE owner=?",(actor.id,)).fetchone()
        return dict(row) if row else {"enabled":True,"quiet_start":0,"quiet_end":0}


@router.put("/{profile}/notification-preferences",status_code=204)
def set_schedule_preferences(profile: str, payload: SchedulePreferences, request: Request):
    actor=require(request,"patient")
    confirmed(payload.confirmed)
    with connect() as db:
        subject(db,actor,profile,owner=True,records=False)
        db.execute("""INSERT INTO scheduling_preferences VALUES(?,?,?,?) ON CONFLICT(owner) DO UPDATE SET
                      enabled=excluded.enabled,quiet_start=excluded.quiet_start,quiet_end=excluded.quiet_end""",
                   (actor.id,payload.enabled,payload.quiet_start,payload.quiet_end))


@router.put("/{profile}/tasks/{task}/outcome",status_code=204)
def report_outcome(profile: str, task: str, payload: Outcome, request: Request):
    actor = require(request,"patient")
    confirmed(payload.confirmed)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        view = subject(db,actor,profile,owner=True)
        row = db.execute("SELECT * FROM care_tasks WHERE id=? AND profile=?", (task,view["id"])).fetchone()
        if not row:
            fail(404,"Care task not found.")
        if row["outcome"]==payload.outcome:
            return
        db.execute("UPDATE care_tasks SET outcome=?,reported=unixepoch() WHERE id=?", (payload.outcome,task))
        audit(db,actor.id,"care_task_outcome_recorded",task)
        if payload.outcome == "worse":
            notify(db,actor.id,"You reported feeling worse. Contact a qualified clinician. In an emergency, call 112 in India.","symptoms")
            routing = list(db.execute("""SELECT c.doctor,c.scopes FROM care_requests c JOIN users u ON u.id=c.doctor
                JOIN professional_profiles d ON d.doctor=c.doctor WHERE c.profile=? AND c.state='accepted'
                AND u.active=1 AND d.status IN ('verified','demo') AND (c.id=? OR ? IS NULL)""",(view["id"],row["care"],row["care"])))
            for item in routing:
                if "tracking" in json.loads(item["scopes"]):
                    notify(db,item["doctor"],"An authorized care check-in reported worsening.","patients")


@monitoring.get("/{care}/timeline")
def care_timeline(care: str, request: Request):
    actor = require(request,"doctor")
    with connect() as db:
        row = link(db,actor,care)
        profile = db.execute("SELECT * FROM health_profiles WHERE id=?", (row["profile"],)).fetchone()
        scopes = set(json.loads(row["scopes"]))
        entries = timeline(db,profile,scopes,care=care)
        task_rows = [dict(task) for task in db.execute("""SELECT id,kind,title,due,outcome,reported FROM care_tasks
            WHERE profile=? AND (care=? OR care IS NULL) ORDER BY due DESC LIMIT 60""",
            (row["profile"],care))] if "tracking" in scopes else []
        return {"timeline":entries,"tasks":task_rows}


@router.get("/{profile}/export")
def export_profile(profile: str, request: Request):
    actor = require(request,"patient")
    with connect() as db:
        view = subject(db,actor,profile,owner=True,records=False)
        key = view["id"]
        rows = [dict(row) for row in db.execute("""SELECT id,label,created,saved,corrections,extraction FROM reports
            WHERE coalesce(profile,patient)=? ORDER BY created DESC""",(key,))]
        for item in rows:
            item["corrections"] = json.loads(item["corrections"])
            item["extraction"] = json.loads(item["extraction"])
            item["original_url"] = "/api/reports/" + item["id"] + "/original"
        payload = {"profile":dict(view),"timeline":timeline(db,view,SCOPES,own_notes=True),"reports":rows,
                   "tasks":[dict(row) for row in db.execute("SELECT * FROM care_tasks WHERE profile=?", (key,))],
                   "recurring_tasks":[dict(row) for row in db.execute("SELECT * FROM recurring_care_tasks WHERE profile=?",(key,))],
                   "measurements":[dict(row) for row in db.execute("SELECT * FROM tracked_health WHERE profile=?", (key,))],
                   "health_records":[{"id":row["id"],"kind":row["kind"],**json.loads(row["payload"])}
                     for row in db.execute("SELECT id,kind,payload FROM records WHERE coalesce(profile,patient)=?",(key,))],
                   "reminders":[dict(row) for row in db.execute("SELECT * FROM reminders WHERE profile=?",(key,))],
                   "memory_notes":[dict(row) for row in db.execute("SELECT * FROM memory_notes WHERE profile=?",(key,))],
                   "intakes":[dict(row) for row in db.execute("SELECT * FROM symptom_intakes WHERE profile=?",(key,))],
                   "intake_answers":[dict(row) for row in db.execute("""SELECT a.* FROM intake_answers a
                         JOIN symptom_intakes i ON i.id=a.entry WHERE i.profile=?""",(key,))],
                   "consultations":[dict(row) for row in db.execute("SELECT * FROM care_requests WHERE profile=?",(key,))],
                   "approved_items":[dict(row) for row in db.execute("""SELECT d.* FROM clinical_drafts d JOIN care_requests c
                         ON c.id=d.care WHERE c.profile=? AND d.state='approved'""",(key,))]}
        audit(db,actor.id,"profile_exported",key)
    return JSONResponse(payload,headers={"Content-Disposition":'attachment; filename="ezcare-profile.json"'})


@router.delete("/{profile}/data",status_code=204)
def erase_profile_data(profile: str, payload: Purge, request: Request):
    from .accounts import rate_limit

    actor = require(request,"patient")
    confirmed(payload.confirmed)
    rate_limit(f"profile-erase:{actor.id}",4,60)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        view = subject(db,actor,profile,owner=True,records=False)
        password = db.execute("SELECT password FROM users WHERE id=?",(actor.id,)).fetchone()[0]
        if not verify_password(payload.password,password):
            fail(403,"Current password is incorrect.")
        db.execute("""UPDATE conversation_actions SET state='cancelled',grant_json='{}' WHERE state='ready'
            AND conversation IN (SELECT id FROM conversations WHERE owner=?)""",(actor.owner,))
        key = view["id"]
        for table in ("care_tasks","recurring_care_tasks","tracked_health","symptom_intakes","memory_notes","reminders","caregiver_grants"):
            db.execute(f"DELETE FROM {table} WHERE profile=?", (key,))
        for table in ("clinical_drafts","booked_visits"):
            db.execute(f"DELETE FROM {table} WHERE care IN (SELECT id FROM care_requests WHERE profile=?)",(key,))
        db.execute("DELETE FROM care_requests WHERE profile=?",(key,))
        for table in ("reports","records"):
            db.execute(f"DELETE FROM {table} WHERE coalesce(profile,patient)=?",(key,))
        db.execute("""UPDATE health_profiles SET allergies='',year_of_birth=NULL,preferred_doctor=NULL,
            surgical_history='',family_history='',emergency_contact='',revised_at=unixepoch() WHERE id=?""",(key,))
        audit(db,actor.id,"profile_health_data_erased",key)
