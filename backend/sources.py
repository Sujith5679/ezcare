import hashlib
import json
import sqlite3
from contextlib import closing


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def readonly(path, *, immutable=True):
    query = "?mode=ro&immutable=1" if immutable else "?mode=ro"
    db = sqlite3.connect(path.resolve(strict=True).as_uri() + query, uri=True)
    db.execute("PRAGMA query_only=1")
    return closing(db)
