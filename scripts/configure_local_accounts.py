"""Create the private password-hash store for the two optional local accounts."""

import getpass
import json
from uuid import uuid4

from backend import config
from backend.auth.local_development import hash_file, provision
from backend.auth.session import password_hash, verify_password
from backend.database import initialize


def configure(passwords):
    if set(passwords) != set(config.LOCAL_ACCOUNTS) or not all(1 <= len(value) <= 128 for value in passwords.values()):
        raise ValueError("Supply a password for each local account.")
    path = hash_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    previous = json.loads(path.read_bytes()) if path.is_file() else {}
    if not isinstance(previous, dict):
        raise ValueError("The local account hash store must be a JSON object.")
    hashes = {}
    for email, password in passwords.items():
        existing = previous.get(email, "")
        try:
            same_password = verify_password(password, existing)
        except (ValueError, AttributeError):
            same_password = False
        hashes[email] = existing if same_password else password_hash(password)
    temp = path.with_name(f".{uuid4().hex}.tmp")
    try:
        temp.write_text(json.dumps(hashes), encoding="utf-8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    initialize()
    provision()


if __name__ == "__main__":
    if not config.LOCAL_DEVELOPMENT:
        raise SystemExit("Enable EZCARE_LOCAL_DEVELOPMENT in the local .env first.")
    configure({email: getpass.getpass(f"Password for {email}: ") for email in config.LOCAL_ACCOUNTS})
    print("The two local accounts are ready.")
