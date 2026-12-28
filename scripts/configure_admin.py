"""Create or reset the local administrator from the workstation console."""
import argparse
from getpass import getpass

from backend.auth.session import EMAIL, password_hash
from backend.database import connect, identifier, initialize
from backend.services.operations import audit


def provision(email, name, password, *, reset=False):
    email = email.strip().lower()
    if not EMAIL.fullmatch(email) or not 1 <= len(name.strip()) <= 70 or not 12 <= len(password) <= 128:
        raise ValueError("Use a valid email, display name and at least 12 password characters.")
    initialize()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id,role FROM users WHERE email=?", (email,)).fetchone()
        if row:
            if row["role"] != "admin" or not reset:
                raise ValueError("This email is already in use. Only an existing admin can be reset here.")
            key = row["id"]
            db.execute("UPDATE users SET password=?,active=1 WHERE id=?", (password_hash(password), key))
            db.execute("DELETE FROM sessions WHERE user_id=?", (key,))
        else:
            key = identifier()
            db.execute("INSERT INTO users(id,email,password,role,name) VALUES(?,?,?,'admin',?)",
                       (key, email, password_hash(password), name.strip()))
        audit(db, key, "local_admin_configured", key)
        return key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="Local administrator")
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    password = getpass("Administrator password: ")
    if password != getpass("Repeat password: "):
        parser.error("Passwords differ.")
    try:
        provision(args.email, args.name, password, reset=args.reset)
    except ValueError as error:
        parser.error(str(error))
    print("Loopback administrator ready.")


if __name__ == "__main__":
    main()
