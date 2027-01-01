"""Recreate the evaluated application snapshot inside the ignored replay directory."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import PurePosixPath
import subprocess
from zipfile import ZipFile

from replay_paths import BUNDLE, REPLAY, REPO


def source_snapshot():
    receipt = json.loads((BUNDLE / "runtime-receipt.json").read_bytes())
    archive = subprocess.check_output(["git", "archive", "--format=zip", receipt["base_commit"]], cwd=REPO)
    with ZipFile(BytesIO(archive)) as files:
        for name, digest in receipt["snapshot"].items():
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError(f"Invalid repository-relative snapshot path: {name}")
            content = files.read(name)
            if sha256(content).hexdigest() != digest:
                content = content.replace(b"\r\n", b"\n")
            if sha256(content).hexdigest() != digest:
                raise ValueError(f"Snapshot mismatch: {name}")
            yield path, content


def main():
    snapshot = list(source_snapshot())
    REPLAY.mkdir(exist_ok=False)
    for name in ("runtime", "runtime-provider-controls"):
        for path, content in snapshot:
            dest = REPLAY / name / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
    print(f"Prepared two isolated replay trees from {len(snapshot)} verified snapshot files.")


if __name__ == "__main__":
    main()
