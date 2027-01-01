"""Create reviewable release copies without changing private evidence or scores."""

import argparse
import json
import re
from pathlib import Path

from pypdf import PdfReader, PdfWriter


ARTIFACTS = (
    "CLINICAL_EVALUATION_CASES.json",
    "CLINICAL_EVALUATION_RESULTS.json",
    "CLINICAL_EVALUATION_TRANSCRIPTS.json",
    "EZCARE_CLINICAL_EVALUATION_REPORT.pdf",
)
RUNTIME_ID = re.compile(r"\b[0-9a-f]{32}\b|\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)
OMIT = {"origin", "opened_at", "app_conversation_id", "capture_diagnostics", "conversation_id", "session_id"}


def response_events(raw):
    if not raw.strip():
        return []
    try:
        return [json.loads(raw)]
    except json.JSONDecodeError:
        return [json.loads(line) for line in raw.splitlines() if line.strip()]


def sanitized(value):
    if isinstance(value, list):
        return [sanitized(item) for item in value]
    if not isinstance(value, dict):
        return RUNTIME_ID.sub("[RUNTIME_ID]", value) if isinstance(value, str) else value
    result = {}
    for key, item in value.items():
        if key in OMIT or key == "conversation" and isinstance(item, str):
            continue
        if key == "raw_response":
            result["response_events"] = sanitized(response_events(item))
        else:
            result[key] = sanitized(item)
    return result


def publish(private, output):
    if private.resolve() == output.resolve():
        raise ValueError("Select a separate output directory for release copies.")
    if any((output / name).exists() for name in ARTIFACTS):
        raise FileExistsError("Existing evaluation artifacts require a new output directory.")
    output.mkdir(parents=True, exist_ok=True)
    cases_name, results_name, transcripts_name, report_name = ARTIFACTS
    cases_bytes = (private / cases_name).read_bytes()
    results_bytes = (private / results_name).read_bytes()
    transcript = json.loads((private / transcripts_name).read_bytes())
    cleaned = sanitized(transcript)
    for original, release in zip(transcript["cases"], cleaned["cases"], strict=True):
        assert original["scores"] == release["scores"] and original["grading"] == release["grading"]
        for a, b in zip(original["conversation"], release["conversation"], strict=True):
            assert a["message"] == b["message"], "Review text containing an opaque identifier before releasing."

    (output / cases_name).write_bytes(cases_bytes)
    (output / results_name).write_bytes(results_bytes)
    (output / transcripts_name).write_text(json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8", newline="\n")

    reader = PdfReader(private / report_name, strict=True)
    writer = PdfWriter(clone_from=reader)
    writer.metadata = None
    writer.add_metadata({"/Title": "EzCare V0.5.1 Clinical Evaluation"})
    writer.write(output / report_name)
    public_reader = PdfReader(output / report_name, strict=True)
    assert len(reader.pages) == len(public_reader.pages)
    assert all(a.extract_text() == b.extract_text() for a, b in zip(reader.pages, public_reader.pages, strict=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    publish(args.private, args.output)
