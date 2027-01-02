"""Check P3 checksums, fictional JSON, strict PDF and historical source pins."""

import argparse
from hashlib import sha256
import re

from pypdf import PdfReader

from common import BUNDLE, REPO, read, source_digest
from publication import audit_json, pdf_text
from report import TITLE


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def files():
    direct = (path for path in BUNDLE.iterdir() if path.is_file() and path.name != "SHA256SUMS")
    return sorted([*direct, *(BUNDLE / "harness").glob("*.py")])


def verify(rebuild, verify_candidate):
    checksums = BUNDLE / "SHA256SUMS"
    generated = "".join(f"{digest(path)}  {path.relative_to(BUNDLE).as_posix()}\n" for path in files())
    if rebuild:
        checksums.write_text(generated, encoding="ascii", newline="\n")
    assert checksums.read_bytes() == generated.encode("ascii")
    for name in ("fixtures.json", "P3_RESULTS.json", "P3_TRANSCRIPTS.json", "configuration.json"):
        audit_json(read(BUNDLE / name), name)
    reader = PdfReader(BUNDLE / "P3_REPORT.pdf", strict=True)
    assert dict(reader.metadata) == {"/Title": TITLE}
    assert not reader.attachments and reader.xmp_metadata is None and "/ID" not in reader.trailer
    assert not any(key in reader.root_object for key in ("/AA", "/OpenAction", "/AcroForm", "/Names", "/Outlines"))
    assert any("V0.6.4" in page for page in pdf_text(reader))
    about = read(BUNDLE / "configuration.json")
    assert digest(REPO / "evaluations/v0.5.1/CLINICAL_EVALUATION_CASES.json") == about["frozen_v051_cases_sha256"]
    assert digest(REPO / "vendor" / about["gateway"]["wheel"]) == about["gateway"]["wheel_sha256"]
    if verify_candidate:
        assert source_digest() == about["candidate_source_sha256"]
        lockfile = (REPO / "frontend/package-lock.json").read_bytes().replace(b"\r\n", b"\n")
        assert sha256(lockfile).hexdigest() == about["frontend_lockfile_lf_sha256"]
    for doc in (BUNDLE / "README.md", REPO / "docs/v0.6/P3_INTEGRATION_AND_HARDENING.md"):
        for link in re.findall(r"\]\(([^) >]+)\)", doc.read_text(encoding="utf-8")):
            if "://" not in link:
                assert (doc.parent / link.split("#", 1)[0]).exists(), f"Missing relative link in {doc.name}"
    print(f"Verified {len(files())} checksums, JSON, PDF, links, historical case bank and Gateway wheel.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--verify-candidate", action="store_true")
    flags = parser.parse_args()
    verify(flags.rebuild, flags.verify_candidate)
