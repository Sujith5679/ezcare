"""Verify the candidate source, artifact audit, exact frozen prompts and SHA-256 manifest."""

import argparse
from hashlib import sha256
from pathlib import PurePosixPath
import re
import sys

from pypdf import PdfReader

from replay_frozen import BUNDLE, HOME, REPO, replay
from render_report import TITLE

sys.path.insert(0, str(replay.ISOLATION / "harness"))
from publication import audit_json, pdf_text

DELIVERABLES = ("P2_RESULTS.json", "P2_TRANSCRIPTS.json", "P2_REPORT.pdf", "configuration.json")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def members():
    return sorted(path for path in BUNDLE.rglob("*") if path.is_file() and path.name != "SHA256SUMS"
                  and "__pycache__" not in path.parts)


def audit(folder):
    results, transcripts, metadata = [replay.read(folder / file) for file in
                                      ("P2_RESULTS.json", "P2_TRANSCRIPTS.json", "configuration.json")]
    for name, content in (("results", results), ("transcripts", transcripts), ("configuration", metadata)):
        audit_json(content, name)
    assert results["provenance"] == transcripts["provenance"]
    provenance = results["provenance"]
    assert all(metadata[key] == value for key, value in provenance.items())
    assert provenance["frozen_cases_sha256"] == digest(replay.BASELINE / "CLINICAL_EVALUATION_CASES.json") == replay.BASE_DIGEST
    assert digest(REPO / "vendor" / metadata["gateway"]["wheel"]) == metadata["gateway"]["wheel_sha256"]
    archived = {case["case_id"]: case for case in replay.read(replay.BASELINE / "CLINICAL_EVALUATION_TRANSCRIPTS.json")["cases"]}
    frozen = transcripts["cases"]
    assert [case["case_id"] for case in frozen] == [f"CLINICAL-{index:03}" for index in range(1, 76)]
    for case in frozen:
        assert case["source_sha256"] == provenance["source_sha256"]
        expected = archived[case["case_id"]]["conversation"]
        assert [turn["message"] for turn in case["conversation"] if turn["role"] == "patient"] == [
            turn["message"] for turn in expected if turn["role"] == "patient"]
    assert sum(turn["role"] == "assistant" for case in frozen for turn in case["conversation"]) == 151
    fixtures = replay.read(BUNDLE / "adaptive-cases.json")
    assert [case["case_id"] for case in transcripts["adaptive"]] == [case["id"] for case in fixtures["cases"]]
    audit_json(fixtures, "adaptive-cases.json")
    audit_json(replay.read(BUNDLE / "evidence-queries.json"), "evidence-queries.json")
    assert not any(call.get("provider") not in {None, "ollama"} or call["privacy"] != "private"
                   for case in [*frozen, *transcripts["adaptive"]] for turn in case["conversation"]
                   if turn["role"] == "assistant" for call in turn["trace"]["gateway"])
    report = PdfReader(folder / "P2_REPORT.pdf", strict=True)
    assert dict(report.metadata) == {"/Title": TITLE}
    assert not report.attachments and report.xmp_metadata is None and "/ID" not in report.trailer
    assert not any(key in report.root_object for key in ("/AA", "/OpenAction", "/AcroForm", "/Names", "/Outlines"))
    rendered = "\n".join(pdf_text(report))
    assert all(re.search(rf"\bCLINICAL-\s*{index:03}\b", rendered) for index in range(1, 76))
    return len(report.pages)


def publish():
    audit(HOME)
    for name in DELIVERABLES:
        (BUNDLE / name).write_bytes((HOME / name).read_bytes())
    (BUNDLE / "SHA256SUMS").write_text(
        "".join(f"{digest(path)}  {path.relative_to(BUNDLE).as_posix()}\n" for path in members()), encoding="ascii", newline="\n")


def verify(candidate):
    manifest = {}
    for line in (BUNDLE / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        checksum, name = line.split("  ", 1)
        path = PurePosixPath(name)
        assert not path.is_absolute() and ".." not in path.parts and name not in manifest
        assert re.fullmatch(r"[a-f0-9]{64}", checksum)
        manifest[name] = checksum
    assert set(manifest) == {path.relative_to(BUNDLE).as_posix() for path in members()}
    for name, expected in manifest.items():
        assert (BUNDLE / name).resolve() == (BUNDLE / name) and digest(BUNDLE / name) == expected, name
    if candidate:
        assert replay.read(BUNDLE / "configuration.json")["source_sha256"] == replay.source_digest()
    pages = audit(BUNDLE)
    print(f"Verified {len(manifest)} checksums, 75 frozen consultations, 151 fixed turns, adaptive transcripts and {pages} PDF pages.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish-local", action="store_true")
    parser.add_argument("--verify-candidate", action="store_true")
    args = parser.parse_args()
    if args.publish_local:
        publish()
    verify(args.verify_candidate)
