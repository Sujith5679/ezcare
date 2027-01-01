"""Verify public evaluation provenance, completeness and redaction invariants."""

import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import urlsplit

from pypdf import PdfReader

from replay_paths import BUNDLE
from sanitize_artifacts import ARTIFACTS, RUNTIME_ID, sanitized


TOKEN = re.compile(r"\b(?:gsk_[\w-]{12,}|gh[pousr]_[\w-]{20,}|github_pat_[\w-]{25,}|AKIA[A-Z0-9]{16}|sk-[\w-]{18,})\b|PRIVATE KEY-----", re.I)
LOCAL_PATH = re.compile(r"(?i)(?:[a-z]:[\\/]+(?:users|program files)|file:/+|/home/\w+/|/users/\w+/)")
SESSION = re.compile(r"\b(?:127\.0\.0\.1|localhost)\b|\b20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
EMAIL = re.compile(r"\b[\w.%+-]+@[\w.-]+\.[a-z]{2,}\b", re.I)
BLOCKED_FIELDS = {"origin", "opened_at", "app_conversation_id", "capture_diagnostics", "raw_response",
                  "password", "credentials", "cookie", "access_token", "session_id", "conversation_id"}


def digest(data):
    return sha256(data).hexdigest()


def check_json(value):
    if isinstance(value, dict):
        assert not BLOCKED_FIELDS.intersection(value), "Unexpected private metadata key"
        for child in value.values():
            check_json(child)
    elif isinstance(value, list):
        for child in value:
            check_json(child)
    elif isinstance(value, str):
        assert not any(pattern.search(value) for pattern in (TOKEN, LOCAL_PATH, SESSION, EMAIL, RUNTIME_ID)), "Sensitive value pattern in JSON"


def covered_files():
    return sorted(path.relative_to(BUNDLE).as_posix() for path in BUNDLE.rglob("*")
                  if path.is_file() and path.name != "SHA256SUMS" and "__pycache__" not in path.parts)


def verify(private=None):
    manifest = dict((path, sha) for sha, path in (line.split("  ", 1) for line in
                                                 (BUNDLE / "SHA256SUMS").read_text(encoding="ascii").splitlines()))
    assert sorted(manifest) == covered_files(), "Checksum manifest does not cover the bundle"
    for path, checksum in manifest.items():
        relative = PurePosixPath(path)
        assert not relative.is_absolute() and ".." not in relative.parts
        assert digest((BUNDLE / relative).read_bytes()) == checksum, path

    names = ARTIFACTS[:3]
    cases, results, transcripts = [json.loads((BUNDLE / name).read_bytes()) for name in names]
    for artifact in (cases, results, transcripts):
        check_json(artifact)
    case_sha = digest((BUNDLE / names[0]).read_bytes())
    assert case_sha == transcripts["case_sha256"] == results["case_sha256"]
    assert case_sha == (BUNDLE / "CLINICAL_EVALUATION_CASES.sha256").read_text(encoding="ascii").strip()
    assert len(cases["cases"]) == len(results["cases"]) == len(transcripts["cases"]) == 91
    assert len(transcripts["prior_capture_attempts_not_used_for_scoring"]) == 30
    for case, result, transcript in zip(cases["cases"], results["cases"], transcripts["cases"], strict=True):
        assert case["case_id"] == result["case_id"] == transcript["case_id"]
        assert transcript["grading"] == result and transcript["scores"] == result["scores"]
        if case["attachment"]:
            assert digest((BUNDLE / "fixtures" / case["attachment"]).read_bytes()) == case["attachment_sha256"]

    pdf = PdfReader(BUNDLE / ARTIFACTS[3], strict=True)
    assert set(pdf.metadata) == {"/Title"}
    assert not pdf.attachments and pdf.xmp_metadata is None and "/ID" not in pdf.trailer
    assert not any(key in pdf.root_object for key in ("/OpenAction", "/AA", "/AcroForm", "/Names"))
    text = []
    for page in pdf.pages:
        text.append(page.extract_text())
        for ref in page.get("/Annots", []):
            action = ref.get_object().get("/A", {})
            assert not action or action["/S"] == "/URI"
            if action:
                target = urlsplit(action["/URI"])
                assert target.scheme == "https" and target.hostname and not target.username
                assert not any(pattern.search(action["/URI"]) for pattern in (TOKEN, LOCAL_PATH, SESSION, EMAIL, RUNTIME_ID))
    combined = "\n".join(text)
    assert all(case["case_id"] in combined for case in cases["cases"])
    assert not any(pattern.search(combined) for pattern in (TOKEN, LOCAL_PATH, SESSION, EMAIL, RUNTIME_ID))

    if private:
        for name in names[:2]:
            assert (private / name).read_bytes() == (BUNDLE / name).read_bytes(), name
        assert sanitized(json.loads((private / names[2]).read_bytes())) == transcripts
        original = PdfReader(private / ARTIFACTS[3], strict=True)
        assert [page.extract_text() for page in original.pages] == text
    print(f"Verified {len(manifest)} release files, 91 scored cases and all {len(pdf.pages)} PDF pages.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare-private", type=Path)
    verify(parser.parse_args().compare_private)
