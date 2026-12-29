"""Automatic routing honors the current identity's local-only preference."""
from ..auth.session import get_actor
from ..database import connect


def scope(actor):
    if actor.id:
        return "user_online_assistance", "user_id", actor.id
    return "guest_online_assistance", "session_id", actor.session


def allowed(request, actor):
    current = get_actor(request)
    if current is None or current != actor:
        return False
    table, key, value = scope(current)
    with connect() as db:
        row = db.execute(f"SELECT enabled FROM {table} WHERE {key}=?", (value,)).fetchone()
        return row is None or bool(row["enabled"])


def set_preference(actor, enabled):
    table, key, value = scope(actor)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM sessions WHERE id=? AND expires>unixepoch()", (actor.session,)).fetchone():
            return False
        db.execute(f"INSERT INTO {table}({key},enabled) VALUES(?,?) "
                   f"ON CONFLICT({key}) DO UPDATE SET enabled=excluded.enabled", (value, int(enabled)))
        return True
