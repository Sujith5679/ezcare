"""Audit and verify the Git-eligible P1 evaluation. Raw receipts stay in data."""

import argparse
from hashlib import sha256
import json
from pathlib import PurePosixPath
import re
import sys

from pypdf import PdfReader

from replay import BASELINE, BASE_DIGEST, BUNDLE, HOME, ISOLATION, REPO, read, source_digest, write
from report import TITLE

sys.path.insert(0, str(ISOLATION / "harness"))
from publication import audit_json, pdf_text

ARTIFACTS = ("P1_RESULTS.json", "P1_TRANSCRIPTS.json", "P1_REPORT.pdf")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def members():
    return sorted(path for path in BUNDLE.rglob("*") if path.is_file() and path.name != "SHA256SUMS"
                  and "__pycache__" not in path.parts)


def audit(folder):
    results, transcript = (read(folder / name) for name in ARTIFACTS[:2])
    audit_json(results, ARTIFACTS[0])
    audit_json(transcript, ARTIFACTS[1])
    assert results["provenance"] == transcript["provenance"]
    assert results["provenance"]["frozen_cases_sha256"] == digest(BASELINE / "CLINICAL_EVALUATION_CASES.json") == BASE_DIGEST
    cases = transcript["cases"]
    assert [item["case_id"] for item in cases] == [f"CLINICAL-{index:03}" for index in range(1, 76)]
    assert sum(turn["role"] == "assistant" for item in cases for turn in item["conversation"]) == 151
    assert all(item["source_sha256"] == results["provenance"]["source_sha256"] for item in cases)
    assert len(transcript["development_live"]) == len(read(BUNDLE / "development-cases.json")["cases"])
    assert not any(call.get("provider") not in {None, "ollama"} for case in cases
                   for turn in case["conversation"] if turn["role"] == "assistant"
                   for call in turn["trace"]["gateway"])
    reader = PdfReader(folder / ARTIFACTS[2], strict=True)
    assert dict(reader.metadata) == {"/Title": TITLE}
    assert not reader.attachments and reader.xmp_metadata is None and "/ID" not in reader.trailer
    assert not any(key in reader.root_object for key in ("/AA", "/OpenAction", "/AcroForm", "/Names"))
    text = "\n".join(pdf_text(reader))
    assert all(re.search(rf"\bCLINICAL-\s*{index:03}\b", text) for index in range(1, 76))
    return len(reader.pages)


def publish():
    audit(HOME)
    for name in ARTIFACTS:
        (BUNDLE / name).write_bytes((HOME / name).read_bytes())
    prior = read(ISOLATION / "configuration.json")
    state = read(HOME / "run.json")
    metadata = {
        **state,
        "application_source": "Uncommitted candidate. The backend Python and SQL tree digest is normalized to LF.",
        "gateway": prior["gateway"],
        "runtime": prior["runtime"],
        "replay": "The ASGI harness used local-only inference, a separate SQLite database and the 151 published patient turns.",
        "application_requirements_sha256": digest(REPO / "requirements.txt"),
        "prior_browser_application_revision": prior["application"]["revision"],
        "asset_note": "The existing approved local reference assets were used if present. Weights and corpus assets are external.",
    }
    write(BUNDLE / "configuration.json", metadata)
    (BUNDLE / "SHA256SUMS").write_text(
        "".join(f"{digest(path)}  {path.relative_to(BUNDLE).as_posix()}\n" for path in members()),
        encoding="ascii", newline="\n",
    )


def verify(candidate):
    manifest = {}
    for line in (BUNDLE / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        checksum, name = line.split("  ", 1)
        relative = PurePosixPath(name)
        assert not relative.is_absolute() and ".." not in relative.parts and name not in manifest
        assert re.fullmatch(r"[a-f0-9]{64}", checksum)
        manifest[name] = checksum
    assert sorted(manifest) == sorted(path.relative_to(BUNDLE).as_posix() for path in members())
    for name, expected in manifest.items():
        assert (BUNDLE / name).resolve() == (BUNDLE / name) and digest(BUNDLE / name) == expected, name
    metadata = read(BUNDLE / "configuration.json")
    audit_json(metadata, "configuration.json")
    audit_json(read(BUNDLE / "development-cases.json"), "development-cases.json")
    assert digest(REPO / "vendor" / metadata["gateway"]["wheel"]) == metadata["gateway"]["wheel_sha256"]
    if candidate:
        assert metadata["source_sha256"] == source_digest()
    pages = audit(BUNDLE)
    print(f"Verified {len(manifest)} checksums, all 75 frozen consultations, 151 fixed turns and {pages} PDF pages.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish-local", action="store_true", help="Copy the audited run into this review directory.")
    parser.add_argument("--verify-candidate", action="store_true", help="Check the current backend source fingerprint.")
    args = parser.parse_args()
    if args.publish_local:
        publish()
    verify(args.verify_candidate)
