"""Reproduce an authorized local PDF in throwaway storage and emit aggregate results only."""

import argparse
import asyncio
import ctypes
import json
import re
import shutil
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi.testclient import TestClient

from backend import config
from backend.api.reports import render
from backend.auth import demo
from backend.main import app
from backend.services.documents import pipeline, worker

FIELDS = ("test_name", "value", "unit", "reference_range")


def peak_mib():
    if not hasattr(ctypes, "WinDLL"):
        return None

    class Counters(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
            (name, ctypes.c_size_t) for name in ("peak", "resident", "peak_paged", "paged",
                                                 "peak_unpaged", "unpaged", "pagefile", "peak_pagefile")
        ]

    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    psapi = ctypes.WinDLL("psapi")
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
    counters = Counters()
    counters.size = ctypes.sizeof(counters)
    return round(counters.peak / 1024**2, 1) if psapi.GetProcessMemoryInfo(
        kernel.GetCurrentProcess(), ctypes.byref(counters), counters.size,
    ) else None


def shape(report):
    rows = report["findings"]
    return {"pages": len(report["pages"]), "page_states": dict(Counter(page["status"] for page in report["pages"])),
            "findings": len(rows), "complete_rows": sum(all(row.get(key) for key in FIELDS) for row in rows),
            "pages_with_rows": len({row["test_name"]["page"] for row in rows}),
            "missing": {key: sum(not row.get(key) for row in rows) for key in FIELDS}}


def independent_text(path):
    """Group PDFium glyphs by vertical position without using the worker's table parser."""
    import pypdfium2 as pdfium

    lines = {}
    with pdfium.PdfDocument(str(path)) as pdf:
        for index in range(len(pdf)):
            with closing(pdf[index]) as page, closing(page.get_textpage()) as text:
                buckets = {}
                for offset in range(text.count_chars()):
                    codepoint = pdfium.raw.FPDFText_GetUnicode(text.raw, offset)
                    if not codepoint or chr(codepoint).isspace():
                        continue
                    left, bottom, right, top = text.get_charbox(offset)
                    angle = pdfium.raw.FPDFText_GetCharAngle(text.raw, offset)
                    x, y = ctypes.c_double(), ctypes.c_double()
                    if top - bottom <= 0 or abs(angle) > 0.05 or not pdfium.raw.FPDFText_GetCharOrigin(
                            text.raw, offset, ctypes.byref(x), ctypes.byref(y)):
                        continue
                    baseline = round(y.value)
                    match = next((key for key in (baseline, baseline - 1, baseline + 1)
                                  if key in buckets), baseline)
                    buckets.setdefault(match, []).append((left, right, chr(codepoint)))
                rows = []
                for baseline, glyphs in sorted(buckets.items(), reverse=True):
                    assembled = []
                    previous = None
                    for left, right, char in sorted(glyphs):
                        if previous is not None and left - previous > 1.0:
                            assembled.append(" ")
                        assembled.append(char)
                        previous = right
                    rows.append((baseline, " ".join("".join(assembled).casefold().split())))
                lines[index + 1] = rows
    return lines


def agreement(report, source):
    compared, matched = Counter(), Counter()
    complete, matching_complete = 0, 0

    def same_cell(literal, line):
        atoms = re.findall(r"\s+|\S", literal.casefold())
        pattern = r"\s*".join(re.escape(atom) for atom in atoms if not atom.isspace())
        return bool(re.search(r"(?<![\w.])" + pattern + r"(?![\w.])", line))

    for row in report["findings"]:
        cells = {key: row[key] for key in FIELDS if row.get(key)}
        name = " ".join(cells["test_name"]["text"].casefold().split())
        page = cells["test_name"]["page"]
        nearby = [line for _, line in source.get(page, []) if same_cell(name, line)]
        for key, item in cells.items():
            compared[key] += 1
            value = " ".join(item["text"].casefold().split())
            if any(same_cell(value, line) for line in nearby):
                matched[key] += 1
        if len(cells) == len(FIELDS):
            complete += 1
            matching_complete += any(all(same_cell(item["text"], line) for item in cells.values()) for line in nearby)
    return {"fields_checked": dict(compared), "same_line_agreement": dict(matched),
            "complete_rows_checked": complete, "all_four_same_line": matching_complete}


def timed(action):
    began = perf_counter()
    try:
        result = action()
    except Exception as error:
        return {"seconds": round(perf_counter() - began, 3), "error_type": type(error).__name__,
                "error_code": getattr(error, "code", None)}
    return {**result, "seconds": round(perf_counter() - began, 3)}


def verify(source, scratch):
    # Keep the owner database, normal launch directory and provider credential unused.
    config.DB = scratch / "temporary.sqlite3"
    config.UPLOADS = scratch / "upload"
    config.UPLOADS.mkdir()
    demo.CREDENTIALS = scratch / "demo-credentials.json"
    config.GROQ_KEY = ""
    config.PROVIDER = "groq"
    config.MODEL = "openai/gpt-oss-20b"
    config.GATEWAY_POLICY = None
    config.LOCAL_MEDICAL_MODEL = ""
    config.FICTIONAL_DEMO = False
    config.LIVE = False
    candidate = scratch / "source.pdf"
    shutil.copyfile(source, candidate)
    original = candidate.read_bytes()
    result = {"size_bytes": len(original)}
    direct = {}

    def worker_result():
        direct.update(render(worker.extract(candidate, "application/pdf")))
        return {**shape(direct), "process_peak_working_set_mib": peak_mib()}

    result["direct"] = timed(worker_result)
    result["bounded_worker"] = timed(lambda: shape(render(asyncio.run(pipeline.extract(candidate, "application/pdf")))))
    if direct:
        result["pdfium_cross_check"] = timed(lambda: agreement(direct, independent_text(candidate)))
    with TestClient(app, base_url="http://127.0.0.1:8780") as client:
        client.post("/api/guest").raise_for_status()

        def records():
            response = client.post("/api/reports", files={"file": ("sample.pdf", original, "application/pdf")})
            if response.status_code != 201:
                return {"status": response.status_code}
            report = response.json()
            received = client.get("/api/reports/" + report["id"] + "/original")
            return {"status": response.status_code, "original_byte_match": received.content == original,
                    **shape(report)}

        def attachment():
            before = {row["id"] for row in client.get("/api/reports").json()}
            response = client.post("/api/conversations/attachments", data={"batch": uuid4().hex,
                "text": "Review this report."}, files={"files": ("sample.pdf", original, "application/pdf")})
            if response.status_code != 200:
                return {"status": response.status_code}
            turn = response.json()
            after = [r["id"] for r in client.get("/api/reports").json() if r["id"] not in before]
            return {"status": response.status_code, "failed_attachments": len(turn.get("failed_attachments", [])),
                    "report_views": [shape(client.get("/api/reports/" + key).json()) for key in after],
                    "extracted_fields_card": any(card.get("title") == "Extracted fields"
                                                 for card in turn.get("assistant", {}).get("cards", []))}

        result["medical_records"] = timed(records)
        result["chat_attachment"] = timed(attachment)
    result["temporary_worker_entries_after_requests"] = len(list(config.UPLOADS.iterdir()))
    return result


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--file", type=Path, required=True)
    args.add_argument("--output", type=Path, required=True)
    options = args.parse_args()
    destination = options.output.resolve()
    if not destination.is_relative_to(config.DATA.resolve()):
        args.error("Store the aggregate receipt in EzCare's ignored data directory.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix="document-audit-") as folder:
        result = verify(options.file.resolve(), Path(folder))
    destination.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
