"""Install approved, original synthetic reference fixtures by content hash."""
import argparse
import json
from pathlib import Path, PurePosixPath
from shutil import copyfile
from tempfile import TemporaryDirectory

from backend import config
from backend.sources import file_hash


def legal_relative(name):
    rel = PurePosixPath(name)
    if not name or rel.is_absolute() or rel.as_posix() != name or any(
        part in {".", ".."} or ":" in part or "\\" in part for part in rel.parts
    ):
        raise ValueError("Invalid manifest path.")
    return Path(*rel.parts)


def migrate(workspace, manifest, destination):
    packet = json.loads(manifest.read_bytes())
    if packet["version"] != 1 or not packet["files"]:
        raise ValueError("Unsupported evaluation receipt.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        verify(destination, packet)
        return False
    roots = {"Core": workspace / "ezcare core", "Model": workspace / "ezcare model"}
    with TemporaryDirectory(prefix="fixture-stage-", dir=destination.parent) as stage:
        target = Path(stage) / "fixtures"
        for row in packet["files"]:
            root = roots[row["origin"]].resolve(strict=True)
            source = (root / legal_relative(row["source"])).resolve(strict=True)
            copy = target / legal_relative(row["destination"])
            if (not source.is_relative_to(root) or source.stat().st_size != row["bytes"]
                    or file_hash(source) != row["sha256"] or copy.exists()):
                raise ValueError(f"Fixture receipt mismatch for {row['destination']}.")
            copy.parent.mkdir(parents=True, exist_ok=True)
            copyfile(source, copy)
        copyfile(manifest, target / "receipt.json")
        verify(target, packet)
        target.rename(destination)
    return True


def verify(destination, packet):
    if json.loads((destination / "receipt.json").read_bytes()) != packet:
        raise ValueError("The existing fixture collection has a different receipt.")
    for row in packet["files"]:
        path = (destination / legal_relative(row["destination"])).resolve(strict=True)
        if (not path.is_relative_to(destination.resolve()) or path.stat().st_size != row["bytes"]
                or file_hash(path) != row["sha256"]):
            raise ValueError(f"Installed fixture receipt mismatch for {row['destination']}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--workspace", type=Path, help="Workspace with the two read-only source repositories.")
    modes.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    manifest = config.ROOT / "docs/evaluation/reference-fixtures.json"
    destination = config.DATA / "datasets/evaluation/reference-v1"
    if args.verify:
        verify(destination, json.loads(manifest.read_bytes()))
        print("Verified the installed original synthetic evaluation fixtures.")
    else:
        copied = migrate(args.workspace.resolve(strict=True), manifest, destination)
        print("Installed and verified the synthetic evaluation fixtures." if copied else "Matching fixtures already installed.")


if __name__ == "__main__":
    main()
