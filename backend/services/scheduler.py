"""Persist due and missed local reminders in one SQLite transaction."""
import asyncio
import logging

from ..database import connect
from .workspace import notify, now

log = logging.getLogger(__name__)


def run_due(clock=None):
    current = now() if clock is None else clock
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM guest_reports WHERE expires<=?", (current,))
        db.execute("DELETE FROM reports WHERE saved=0 AND created<=?-86400", (current,))
        db.execute("DELETE FROM conversations WHERE owner IN (SELECT 'guest:' || id FROM sessions WHERE user_id IS NULL AND expires<=?)", (current,))
        db.execute("DELETE FROM sessions WHERE expires<=?", (current,))
        db.execute("DELETE FROM recovery_codes WHERE expires<=?", (current,))
        reminders = db.execute("""SELECT r.id,p.owner FROM reminders r JOIN health_profiles p ON p.id=r.profile
            JOIN users u ON u.id=p.owner AND u.active=1 JOIN consents c ON c.patient=p.owner AND c.scope='records'
              AND c.grantee='self' AND c.granted=1 WHERE r.completed=0 AND r.reminded=0 AND r.due<=? LIMIT 100""", (current,)).fetchall()
        for row in reminders:
            notify(db,row["owner"],"A care reminder is due.","care-plans")
            db.execute("UPDATE reminders SET reminded=1 WHERE id=?", (row["id"],))
        tasks = db.execute("""SELECT t.id,t.due,t.notified,p.owner FROM care_tasks t
            JOIN health_profiles p ON p.id=t.profile JOIN users u ON u.id=p.owner AND u.active=1
            JOIN consents c ON c.patient=p.owner AND c.scope='records' AND c.grantee='self' AND c.granted=1
            WHERE t.outcome IS NULL AND t.due<=? AND (t.notified=0 OR t.due<=?-86400) LIMIT 100""",
            (current,current)).fetchall()
        for row in tasks:
            missed = row["due"] <= current-86400
            if missed:
                db.execute("UPDATE care_tasks SET outcome='missed',notified=1 WHERE id=?", (row["id"],))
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
