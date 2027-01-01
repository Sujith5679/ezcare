"""Audit this evaluation bundle and verify the publication checksums."""

import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

from pypdf import PdfReader

from report import TITLE


BUNDLE = Path(__file__).resolve().parent.parent
REPO = BUNDLE.parents[2]
RUN = REPO / "data/v06-p0-evaluation"
ARTIFACTS = ("P0_RESULTS.json", "P0_TRANSCRIPTS.json", "P0_REPORT.pdf")
sys.path.insert(0, str(REPO / "evaluations/v0.6/model-isolation/harness"))
from publication import audit_json, pdf_text


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def source_digest():
    source = sorted(path for path in (REPO / "backend").rglob("*")
                    if path.suffix in {".py", ".sql"} and "tests" not in path.relative_to(REPO).parts)
    audit = sha256()
    for path in source:
        audit.update(path.relative_to(REPO).as_posix().encode() + b"\0")
        audit.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return audit.hexdigest()


def members():
    return sorted(path for path in BUNDLE.rglob("*") if path.is_file()
                  and path.name != "SHA256SUMS" and "__pycache__" not in path.parts)


def audit(folder):
    results, transcript = (read(folder / name) for name in ARTIFACTS[:2])
    audit_json(results, ARTIFACTS[0])
    audit_json(transcript, ARTIFACTS[1])
    expected = (REPO / "evaluations/v0.5.1/CLINICAL_EVALUATION_CASES.sha256").read_text(encoding="ascii").strip()
    assert results["frozen_cases_sha256"] == expected
    assert len(transcript["asgi"]) == 10 + len(read(BUNDLE / "development-cases.json")["triage"])
    assert len(transcript["browser"]) == 2
    assert sum(len(item["turns"]) for item in transcript["browser"]) == 5
    assert all(turn["visible"] and "online_model" not in turn["stages"]
               for profile in transcript["browser"] for turn in profile["turns"])
    assert sum(item["legacy_guard_released"] is False for item in transcript["gateway_candidate_replay"]
               if item["expected_release"] is None) == 24
    assert results["metrics"]["frozen_critical_laboratory"] == transcript["frozen_laboratory"]["passed"]
    reader = PdfReader(folder / ARTIFACTS[2], strict=True)
    assert dict(reader.metadata) == {"/Title": TITLE}
    assert not reader.attachments and reader.xmp_metadata is None and "/ID" not in reader.trailer
    assert not any(key in reader.root_object for key in ("/AA", "/OpenAction", "/AcroForm", "/Names"))
    text = "\n".join(pdf_text(reader))
    assert all(f"CLINICAL-{index:03}" in text for index in range(41, 51))
    return len(reader.pages)


def create():
    audit(RUN)
    for name in ARTIFACTS:
        (BUNDLE / name).write_bytes((RUN / name).read_bytes())
    baseline = read(REPO / "evaluations/v0.6/model-isolation/configuration.json")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO).decode("ascii").strip()
    configuration = {
        "candidate_application": {"base_revision": revision, "working_tree": "uncommitted P0 candidate",
                                  "backend_source_sha256": source_digest()},
        "comparison_application_revision": baseline["application"]["revision"],
        "gateway": baseline["gateway"],
        "existing_local_model": {"tag": baseline["captured_protocol"]["installed_model"],
                                 "manifest_sha256": baseline["captured_protocol"]["model_digest"]},
        "runtime": baseline["runtime"],
        "note": "Browser live used the existing local model. Gateway archived replay used a mock transport. ASGI outage used an unreachable loopback endpoint.",
    }
    (BUNDLE / "configuration.json").write_text(json.dumps(configuration, ensure_ascii=False, indent=2) + "\n",
                                              encoding="utf-8", newline="\n")
    lines = [f"{digest(path)}  {path.relative_to(BUNDLE).as_posix()}\n" for path in members()]
    (BUNDLE / "SHA256SUMS").write_text("".join(lines), encoding="ascii", newline="\n")


def verify(candidate):
    items = {}
    for line in (BUNDLE / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        expected, relative = line.split("  ", 1)
        path = PurePosixPath(relative)
        assert re.fullmatch(r"[a-f0-9]{64}", expected) and not path.is_absolute() and ".." not in path.parts
        assert relative not in items
        items[relative] = expected
    assert set(items) == {path.relative_to(BUNDLE).as_posix() for path in members()}
    for relative, expected in items.items():
        path = BUNDLE / relative
        assert path.resolve() == path and digest(path) == expected, relative
    configuration = read(BUNDLE / "configuration.json")
    audit_json(configuration, "configuration.json")
    gateway = configuration["gateway"]
    assert digest(REPO / "vendor" / gateway["wheel"]) == gateway["wheel_sha256"]
    if candidate:
        assert source_digest() == configuration["candidate_application"]["backend_source_sha256"]
    pages = audit(BUNDLE)
    print(f"Verified {len(items)} bundle checksums, five browser turns, 24 historical guard candidates and {pages} PDF pages.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish-local", action="store_true", help="Copy the audited local run into this Git-eligible bundle.")
    parser.add_argument("--verify-candidate", action="store_true", help="Compare the current backend to the captured candidate digest.")
    args = parser.parse_args()
    if args.publish_local:
        create()
    verify(args.verify_candidate)
