"""Request-scoped authorization receipts for record-derived chat responses."""

from contextvars import ContextVar
from dataclasses import dataclass, field

from fastapi import HTTPException

from ..database import connect


@dataclass
class AccessJournal:
    principal: object
    observed: dict = field(default_factory=dict)

    def watch(self, db, statement, args):
        key = statement, tuple(args)
        row = db.execute(statement, args).fetchone()
        value = tuple(row) if row is not None else None
        if key in self.observed and self.observed[key] != value:
            self.changed(statement, args)
        self.observed[key] = value

    @staticmethod
    def changed(statement, args):
        if "chat_access_revisions" in statement and args[0] in {"care", "caregiver", "consent"}:
            raise HTTPException(403, "Record authorization changed while composing the reply.")
        raise HTTPException(409, "Record access changed while composing the reply. Open the authorized record again.")

    def validate(self, db):
        actor = self.principal()
        if not actor or not db.execute("""
            SELECT 1 FROM sessions s LEFT JOIN users u ON u.id=s.user_id
            WHERE s.id=? AND s.expires>unixepoch() AND (s.user_id IS NULL OR (u.active=1 AND u.role=?))
        """, (actor.session, actor.role)).fetchone():
            raise HTTPException(401, "Your session has ended.")
        for (statement, args), previous in self.observed.items():
            row = db.execute(statement, args).fetchone()
            if (tuple(row) if row is not None else None) != previous:
                self.changed(statement, args)


journal = ContextVar("ezcare_record_access_journal", default=None)


def begin_read(db):
    if journal.get() is not None and not db.in_transaction:
        db.execute("BEGIN")


def validate(db=None):
    access = journal.get()
    if access is None:
        return
    if db is not None:
        access.validate(db)
    else:
        with connect() as current:
            access.validate(current)


def stamp(db, kind, key):
    if (access := journal.get()) is not None:
        access.watch(db, "SELECT revision FROM chat_access_revisions WHERE kind=? AND subject=?", (kind, key))


def profile_stamp(db, profile):
    if (access := journal.get()) is not None:
        access.watch(db, "SELECT owner FROM health_profiles WHERE id=?", (profile["id"],))
        access.watch(db, "SELECT active FROM users WHERE id=?", (profile["owner"],))
        stamp(db, "consent", profile["owner"])


def consultation_stamp(db, consultation):
    if (access := journal.get()) is not None:
        access.watch(db, "SELECT active FROM users WHERE id=?", (consultation["owner"],))
        access.watch(db, """SELECT p.revision,p.status,u.active FROM professional_profiles p
                             JOIN users u ON u.id=p.doctor WHERE p.doctor=?""", (consultation["doctor"],))
        stamp(db, "consent", consultation["owner"])


def report_stamp(db, report, *, guest=False):
    if (access := journal.get()) is not None:
        if guest:
            access.watch(db, "SELECT expires FROM guest_reports WHERE id=? AND expires>unixepoch()", (report,))
        else:
            access.watch(db, "SELECT saved FROM reports WHERE id=? AND (saved=1 OR created>unixepoch()-86400)", (report,))
        stamp(db, "guest_report" if guest else "report", report)
