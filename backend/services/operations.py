import secrets

from ..auth.session import token_hash


def audit(db, actor, event, target=None):
    db.execute("INSERT INTO audit_events(actor,event,target) VALUES(?,?,?)", (actor, event, target))


def recovery_code(db, user):
    code = secrets.token_urlsafe(24)
    db.execute("""INSERT INTO recovery_codes VALUES(?,?,unixepoch()+86400)
        ON CONFLICT(user_id) DO UPDATE SET token_hash=excluded.token_hash,expires=excluded.expires""",
        (user, token_hash(code)))
    return code
