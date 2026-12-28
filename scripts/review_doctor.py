"""Owner-operated review of an exact fictional professional profile revision."""

import argparse

from backend.database import connect, initialize
from backend.services.workspace import notify


def review(email, revision, decision, reference):
    if decision not in {"verified", "rejected"} or not reference.strip() or len(reference) > 500:
        raise ValueError("Provide a supported decision and a short verification reference.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT p.*,u.demo FROM professional_profiles p JOIN users u ON u.id=p.doctor
                            WHERE u.email=? AND u.role='doctor'""", (email.strip().lower(),)).fetchone()
        if (not row or row["demo"] or row["revision"] != revision or row["status"] != "pending"
                or not all(row[key] for key in ("registration", "authority", "specialty", "qualification", "affiliation"))):
            raise ValueError("The exact pending professional profile is unavailable or incomplete.")
        db.execute("INSERT INTO credential_reviews(doctor,revision,decision,reference) VALUES(?,?,?,?)",
                   (row["doctor"], revision, decision, reference.strip()))
        db.execute("UPDATE professional_profiles SET status=?,review_note=? WHERE doctor=?",
                   (decision, reference.strip(), row["doctor"]))
        notify(db, row["doctor"], "Your professional profile has a review decision.", "professional")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--revision", required=True, type=int)
    parser.add_argument("--decision", required=True, choices=("verified", "rejected"))
    parser.add_argument("--reference", required=True)
    args = parser.parse_args()
    try:
        initialize()
        review(args.email, args.revision, args.decision, args.reference)
    except ValueError as error:
        parser.error(str(error))
    print("The local review decision was saved.")


if __name__ == "__main__":
    main()
