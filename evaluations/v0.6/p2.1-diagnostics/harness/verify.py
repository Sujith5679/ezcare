"""Verify sanitized evaluation artifacts and publish an owner-review snapshot locally."""

import argparse
from hashlib import sha256
from pathlib import PurePosixPath
import re
import sys

from pypdf import PdfReader

from paths import BUNDLE, HOME, P2, REPO, replay
from document import TITLE

sys.path.insert(0, str(replay.ISOLATION / "harness"))
from publication import audit_json, pdf_text

FILES = ("P21_RESULTS.json", "P21_TRANSCRIPTS.json", "P21_REPORT.pdf", "configuration.json")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def members():
    return sorted(path for path in BUNDLE.rglob("*") if path.is_file() and path.name != "SHA256SUMS"
                  and "__pycache__" not in path.parts)


def audit(folder):
    scores, transcript, config = [replay.read(folder / file) for file in (FILES[0], FILES[1], FILES[3])]
    for name, data in zip((FILES[0], FILES[1], FILES[3]), (scores, transcript, config), strict=True):
        audit_json(data, name)
    for file in ("development.json", "adaptive-cases.json", "isolation-rubric.json"):
        audit_json(replay.read(BUNDLE / file), file)
    assert all(config[key] == value for key, value in scores["provenance"].items())
    assert scores["provenance"] == transcript["provenance"]
    assert config["frozen_cases_sha256"] == replay.BASE_DIGEST == digest(replay.BASELINE / "CLINICAL_EVALUATION_CASES.json")
    assert digest(REPO / "vendor" / config["gateway"]["wheel"]) == config["gateway"]["wheel_sha256"]
    frozen = transcript["cases"]
    assert [row["case_id"] for row in frozen] == [f"CLINICAL-{number:03}" for number in range(1, 76)]
    assert sum(turn["role"] == "assistant" for row in frozen for turn in row["conversation"]) == 151
    original = {row["case_id"]: row for row in replay.read(replay.BASELINE / "CLINICAL_EVALUATION_TRANSCRIPTS.json")["cases"]}
    for case in frozen:
        assert case["source_sha256"] == config["source_sha256"]
        assert [(item["message"], item.get("attachment")) for item in case["conversation"] if item["role"] == "patient"] == [
            (item["message"], item.get("attachment")) for item in original[case["case_id"]]["conversation"] if item["role"] == "patient"]
    for label, source in (("baseline", config["benchmark_previous_source"]), ("candidate", config["source_sha256"])):
        cohort = transcript["isolation"][label]
        fixtures = replay.read(BUNDLE / "development.json")["cases"]
        assert [row["case_id"] for row in cohort] == [case["id"] for case in fixtures]
        for row, case in zip(cohort, fixtures, strict=True):
            assert row["source_sha256"] == source and row["model_manifest_sha256"] == replay.MODEL_DIGEST
            assert [turn["patient"] for turn in row["turns"]] == case["turns"]
    assert config["benchmark_previous_source"] == replay.read(P2 / "configuration.json")["source_sha256"]
    assert not any(call["privacy"] != "private" or call.get("provider") not in {None, "ollama"}
                   for case in [*frozen, *transcript["adaptive"]] for turn in case["conversation"] if turn["role"] == "assistant"
                   for call in turn["trace"]["gateway"])
    report = PdfReader(folder / FILES[2], strict=True)
    assert dict(report.metadata) == {"/Title": TITLE}
    assert report.xmp_metadata is None and not report.attachments and "/ID" not in report.trailer
    assert not any(key in report.root_object for key in ("/AA", "/OpenAction", "/AcroForm", "/Names", "/Outlines"))
    printed = "\n".join(pdf_text(report))
    assert all(re.search(rf"\bCLINICAL-\s*{index:03}\b", printed) for index in range(1, 76))
    return len(report.pages)


def publish():
    audit(HOME)
    for file in FILES:
        (BUNDLE / file).write_bytes((HOME / file).read_bytes())
    (BUNDLE / "SHA256SUMS").write_text("".join(f"{digest(path)}  {path.relative_to(BUNDLE).as_posix()}\n" for path in members()),
                                          encoding="ascii", newline="\n")


def verify(candidate):
    manifest = {}
    for line in (BUNDLE / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        checksum, path = line.split("  ", 1)
        rel = PurePosixPath(path)
        assert not rel.is_absolute() and ".." not in rel.parts and path not in manifest and re.fullmatch("[a-f0-9]{64}", checksum)
        manifest[path] = checksum
    assert set(manifest) == {path.relative_to(BUNDLE).as_posix() for path in members()}
    for name, checksum in manifest.items():
        assert (BUNDLE / name).resolve() == BUNDLE / name and digest(BUNDLE / name) == checksum, name
    if candidate:
        assert replay.read(BUNDLE / FILES[3])["source_sha256"] == replay.source_digest()
    print(f"Verified {len(manifest)} checksums, 75 frozen consultations, 151 patient turns, both isolation cohorts and {audit(BUNDLE)} PDF pages.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish-local", action="store_true")
    parser.add_argument("--verify-candidate", action="store_true")
    args = parser.parse_args()
    if args.publish_local:
        publish()
    verify(args.verify_candidate)
