"""Make and restore checksummed SQLite backups on the local workstation."""
import argparse
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from backend import config
from backend.database import connect, initialize
from backend.sources import file_hash
from scripts.launch import ports_available


def database_check(db):
    result = db.execute("PRAGMA quick_check").fetchone()[0]
    if result != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("SQLite integrity checks did not pass.")
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {"users","reports","sessions","consents"}.issubset(tables):
        raise ValueError("This is not an EzCare database.")


def backup(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists() or path.with_suffix(".sha256").exists():
        raise ValueError("Choose a new backup name.")
    path.touch(mode=0o600, exist_ok=False)
    try:
        with closing(sqlite3.connect(config.DB.resolve().as_uri()+"?mode=ro",uri=True)) as source, closing(sqlite3.connect(path)) as target:
            source.backup(target)
            database_check(target)
        path.with_suffix(".sha256").write_text(file_hash(path)+"\n",encoding="ascii")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def restore(path, safety):
    expected = path.with_suffix(".sha256").read_text(encoding="ascii").strip()
    if file_hash(path)!=expected:
        raise ValueError("The restored file does not match its checksum.")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as source:
        database_check(source)
        demo = bool(source.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='fictional_clinic_v051'"
        ).fetchone())
        if demo != config.FICTIONAL_DEMO:
            raise ValueError("Use a backup from the same environment. Fictional clinic and ordinary databases stay separate.")
        if config.DB.is_file():
            backup(safety)
        config.DB.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(config.DB)) as destination:
            source.backup(destination)
    initialize()
    with connect() as db:
        db.execute("DELETE FROM sessions")
        db.execute("DELETE FROM recovery_codes")
        database_check(db)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_mutually_exclusive_group(required=True)
    commands.add_argument("--create", metavar="NAME")
    commands.add_argument("--restore", metavar="NAME")
    parser.add_argument("--confirm",action="store_true")
    args = parser.parse_args()
    name = args.create or args.restore
    if not name or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for char in name):
        parser.error("Use a local backup name containing only letters, digits, hyphens or underscores.")
    home = config.DATA/"backups"
    path = home / (name+".sqlite3")
    config.validate()
    if args.restore:
        if not args.confirm:
            parser.error("Stop EzCare, then pass --confirm to restore.")
        ports_available()
        timestamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
        restore(path,home / f"before-restore-{timestamp}.sqlite3")
        print("Verified restore complete. Sign in again after startup.")
    else:
        print(f"Backup verified at {backup(path)}")


if __name__ == "__main__":
    main()
