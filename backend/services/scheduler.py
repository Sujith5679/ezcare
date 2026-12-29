"""Persist due and missed local reminders in one SQLite transaction."""
import asyncio
import logging
from datetime import datetime

from ..database import connect, identifier
from .workspace import notify, now

log = logging.getLogger(__name__)


def can_notify(db, owner, hour):
    settings=db.execute("SELECT * FROM scheduling_preferences WHERE owner=?",(owner,)).fetchone()
    if settings and not settings["enabled"]:
        return False
    start,end=(settings["quiet_start"],settings["quiet_end"]) if settings else (0,0)
    quiet = start<=hour<end if start<=end else hour>=start or hour<end
    return not quiet


def recurring_tasks(db,current):
    schedules=db.execute("""SELECT r.* FROM recurring_care_tasks r JOIN health_profiles p ON p.id=r.profile
        JOIN users u ON u.id=p.owner AND u.active=1 JOIN consents c ON c.patient=p.owner AND c.scope='records'
        AND c.grantee='self' AND c.granted=1 WHERE r.next_due<=? LIMIT 100""",(current,)).fetchall()
    for row in schedules:
        due=row["next_due"]
        interval=row["interval_seconds"]
        # Catch up the latest overdue occurrence and keep the original cadence.
        due+=((current-due)//interval)*interval
        db.execute("INSERT INTO care_tasks(id,profile,kind,title,due) VALUES(?,?,?,?,?)",
                   (identifier(),row["profile"],row["kind"],row["title"],due))
        db.execute("UPDATE recurring_care_tasks SET next_due=? WHERE id=?",(due+interval,row["id"]))


def upcoming_appointments(db,current,hour):
    rows=db.execute("""SELECT v.id,s.starts,p.owner FROM booked_visits v
        JOIN consultation_slots s ON s.id=v.slot JOIN care_requests r ON r.id=v.care AND r.state='accepted'
        JOIN health_profiles p ON p.id=r.profile JOIN users u ON u.id=p.owner AND u.active=1
        JOIN consents c ON c.patient=p.owner AND c.scope='records' AND c.grantee='self' AND c.granted=1
        WHERE v.status='booked' AND s.starts>? AND s.starts<=? AND NOT EXISTS(
           SELECT 1 FROM appointment_notices n WHERE n.booking=v.id AND n.starts=s.starts)
        ORDER BY s.starts LIMIT 100""",(current,current+86400)).fetchall()
    for row in rows:
        if can_notify(db,row["owner"],hour):
            notify(db,row["owner"],"An EzCare appointment is coming up.","appointments")
            db.execute("INSERT INTO appointment_notices VALUES(?,?)",(row["id"],row["starts"]))


def run_due(clock=None):
    current = now() if clock is None else clock
    hour = datetime.fromtimestamp(current).hour
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM guest_reports WHERE expires<=?", (current,))
        db.execute("DELETE FROM reports WHERE saved=0 AND created<=?-86400", (current,))
        db.execute("DELETE FROM conversations WHERE owner IN (SELECT 'guest:' || id FROM sessions WHERE user_id IS NULL AND expires<=?)", (current,))
        db.execute("DELETE FROM sessions WHERE expires<=?", (current,))
        db.execute("DELETE FROM recovery_codes WHERE expires<=?", (current,))
        db.execute("DELETE FROM conversation_actions WHERE expires<=?", (current,))
        recurring_tasks(db,current)
        upcoming_appointments(db,current,hour)
        reminders = db.execute("""SELECT r.id,p.owner FROM reminders r JOIN health_profiles p ON p.id=r.profile
            JOIN users u ON u.id=p.owner AND u.active=1 JOIN consents c ON c.patient=p.owner AND c.scope='records'
              AND c.grantee='self' AND c.granted=1 WHERE r.completed=0 AND r.reminded=0 AND r.due<=? LIMIT 100""", (current,)).fetchall()
        for row in reminders:
            if not can_notify(db,row["owner"],hour):
                continue
            notify(db,row["owner"],"A care reminder is due.","care-plans")
            db.execute("UPDATE reminders SET reminded=1 WHERE id=?", (row["id"],))
        tasks = db.execute("""SELECT t.id,t.due,t.notified,p.owner FROM care_tasks t
            JOIN health_profiles p ON p.id=t.profile JOIN users u ON u.id=p.owner AND u.active=1
            JOIN consents c ON c.patient=p.owner AND c.scope='records' AND c.grantee='self' AND c.granted=1
            WHERE t.due<=? AND ((t.outcome IS NULL AND (t.notified=0 OR t.due<=?-86400))
              OR (t.outcome='missed' AND t.reported IS NULL AND t.notified<2)) LIMIT 100""",
            (current,current)).fetchall()
        for row in tasks:
            missed = row["due"] <= current-86400
            if missed:
                db.execute("UPDATE care_tasks SET outcome='missed' WHERE id=?", (row["id"],))
            if not can_notify(db,row["owner"],hour):
                continue
            if missed:
                db.execute("UPDATE care_tasks SET notified=2 WHERE id=?", (row["id"],))
            else:
                db.execute("UPDATE care_tasks SET notified=1 WHERE id=?", (row["id"],))
            notify(db,row["owner"],"A care task was missed." if missed else "A care task is due.","care-plans")


async def schedule(stop):
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=20)
        except TimeoutError:
            try:
                await asyncio.to_thread(run_due)
            except Exception as error:
                log.warning("Local scheduler deferred one cycle (%s)",type(error).__name__)
