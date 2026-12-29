"""Verify the retired Core archive without opening the original checkout."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from backend import config


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(root, receipt_path, external):
    receipt = json.loads(receipt_path.read_bytes())
    for key in ("core_history", "research_archive", "migration_manifest", "reference_manifest",
                "historical_sources", "historical_sources_manifest"):
        entry = receipt[key]
        path = (root / entry["destination"]).resolve(strict=True)
        if not path.is_relative_to(root) or path.stat().st_size != entry["bytes"] or file_digest(path) != entry["sha256"]:
            raise ValueError(f"Archive integrity check failed: {key}")

    references = json.loads((root / receipt["reference_manifest"]["destination"]).read_bytes())
    for row in references:
        path = (root / row["destination"]).resolve(strict=True)
        if not path.is_relative_to(root) or path.stat().st_size != row["bytes"] or file_digest(path) != row["sha256"]:
            raise ValueError(f"Reference integrity check failed: {row['destination']}")

    archived = set()
    installed = set()
    with (
        ZipFile(root / receipt["research_archive"]["destination"]) as archive,
        (root / receipt["migration_manifest"]["destination"]).open(encoding="utf-8") as rows,
    ):
        for line in rows:
            row = json.loads(line)
            if row["action"] in ("archive", "archive-exact-duplicate"):
                member = row["destination"].split("!/", 1)[1]
                if member in archived:
                    continue
                with archive.open(member) as stream:
                    actual = hashlib.file_digest(stream, "sha256").hexdigest()
                if archive.getinfo(member).file_size != row["bytes"] or actual != row["sha256"]:
                    raise ValueError(f"Research member integrity check failed: {member}")
                archived.add(member)
            if row["action"] == "already-in-simple" and row["destination"] not in installed:
                path = (root / row["destination"]).resolve(strict=True)
                if not path.is_relative_to(root) or path.stat().st_size != row["bytes"] or file_digest(path) != row["sha256"]:
                    raise ValueError(f"Installed copy does not match Core: {row['destination']}")
                installed.add(row["destination"])
        if archived != set(archive.namelist()):
            raise ValueError("Unlisted member in research archive.")

    supplement = json.loads((root / receipt["historical_sources_manifest"]["destination"]).read_bytes())["files"]
    with ZipFile(root / receipt["historical_sources"]["destination"]) as historical:
        if {row["source"] for row in supplement} != set(historical.namelist()):
            raise ValueError("Unlisted member in historical sources.")
        for row in supplement:
            with historical.open(row["source"]) as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if historical.getinfo(row["source"]).file_size != row["bytes"] or actual != row["sha256"]:
                raise ValueError(f"Historical source integrity check failed: {row['source']}")

    external_count = 0
    if external:
        files = receipt["external_archive"]
        if not files:
            raise ValueError("The external archive receipt has no files.")
        for row in files:
            path = Path(row["destination"])
            if path.stat().st_size != row["bytes"] or file_digest(path) != row["sha256"]:
                raise ValueError(f"External archive integrity check failed: {path.name}")
            external_count += 1
    return len(references), len(archived) + len(supplement), len(installed), external_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--external", action="store_true", help="Also rehash the copy on its recorded archive volume.")
    args = parser.parse_args()
    root = config.ROOT
    receipt = root / "data/audit/core-retirement/CORE_MIGRATION_MANIFEST.json"
    refs, members, installed, external = verify(root, receipt, args.external)
    print(f"Verified {refs:,} references, {members:,} archive members, {installed:,} installed copies and {external:,} external files.")


if __name__ == "__main__":
    main()
