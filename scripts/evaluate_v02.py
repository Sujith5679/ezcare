"""Compare fixed evidence judgments and fictional document transcriptions across revisions."""

import argparse
import json
import math
import os
import re
import statistics
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from backend import config
from backend.api.reports import render
from backend.rag.retrieval import education
from backend.services.documents.worker import extract
from backend.sources import digest
from scripts.evaluate import distance

CASES = (
    ("hypertension", "education", (r"hypertension|blood pressure",)),
    ("What does HbA1c mean?", "education", (r"hba1c|a1c",)),
    ("What is eGFR?", "education", (r"egfr|glomerular filtration rate|chronic kidney disease tests",)),
    ("Wheezing and cough in asthma", "education", (r"asthma|wheez",)),
    ("Asthma and diabetes", "education", (r"asthma", r"diabet")),
    ("High blood pressure and anemia", "education", (r"hypertension|blood pressure", r"an[ae]+mia")),
    ("paracetamol", "education", (r"paracetamol|acetaminophen",)),
    ("What does UACR mean in a laboratory report?", "education", (r"uacr|urine albumin|chronic kidney disease tests",)),
    ("diabetes monitoring", "education", (r"diabet|glyc",)),
    ("Tuberculosis clinical guideline", "guideline", (r"tuberculosis",)),
    ("What about its symptoms?", "education", ()),
    ("zebrastone unicorn", "education", ()),
)
TABLE = (
    "FICTIONAL LAB REPORT",
    "Test             Result     Unit      Reference range",
    "Glucose          93         mg/dL     70-100",
    "Haemoglobin      13.2       g/dL      12-16",
    "Creatinine       0.86       mg/dL     0.5-1.2",
)
GOLD = (("glucose", "93", "mg/dl", "70-100"), ("haemoglobin", "13.2", "g/dl", "12-16"),
        ("creatinine", "0.86", "mg/dl", "0.5-1.2"))
PRESCRIPTION = ("FICTIONAL PRINTED PRESCRIPTION", "Medicine: Examplemed; Strength: 10 mg")
CONTROLS = (
    dict(document="fixture-a", excerpt="Fictional marker is reported in the lab panel."),
    dict(document="fixture-b", excerpt="Fictional marker is not reported in the lab panel."),
)


def rag():
    output = []
    for query, purpose, labels in CASES:
        start = time.perf_counter()
        items, mode = education(query, purpose=purpose)
        elapsed = time.perf_counter() - start
        hits = [[i for i, label in enumerate(labels) if re.search(label, item["title"], re.I)] for item in items]
        grounding_labels = tuple(label.replace("|chronic kidney disease tests", "") for label in labels)
        grounded = [any(re.search(grounding_labels[i], item["excerpt"], re.I) for i in matches)
                    for item, matches in zip(items, hits, strict=True)]
        output.append(dict(query=query, mode=mode, seconds=round(elapsed, 4), labels=len(labels), hits=hits,
                           grounded=grounded, titles=[item["title"] for item in items],
                           integrity=[item["url"].startswith("https://") and bool(item["locator"])
                                      and digest(item["excerpt"].encode()) == item["sha256"] for item in items]))
    try:
        from backend.rag.retrieval import opposing_pair
    except ImportError:
        conflict = False
    else:
        conflict = opposing_pair(CONTROLS, {"marker"}) == list(CONTROLS)
    return dict(cases=output, literal_opposition_detected=conflict)


def label(value):
    return re.sub(r"\s+", "", value.casefold()).replace("–", "-").replace("−", "-")


def picture(lines, variant):
    font_name = "consolai.ttf" if variant == "cursive_type" else "consola.ttf"
    font_path = Path(os.environ.get("WINDIR", "")) / "Fonts" / font_name
    font = ImageFont.truetype(str(font_path), 34) if font_path.exists() else ImageFont.load_default(size=34)
    image = Image.new("RGB", (2420 if variant == "two_columns" else 1300, 480), "white")
    pen = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        pen.text((45, 35 + 75 * i), line, font=font, fill="#b1b1b1" if variant == "low_contrast" else "black")
        if variant == "two_columns":
            pen.text((1215, 35 + 75 * i), line, font=font, fill="black")
    if variant == "rotated":
        image = image.rotate(6, fillcolor="white")
    if variant == "blurred":
        image = image.filter(ImageFilter.GaussianBlur(1.6))
    return image


def transcription(result):
    document = render(result)
    rows = Counter(tuple(label(row[key]["text"]) if row[key] else "" for key in
                         ("test_name", "value", "unit", "reference_range")) for row in document["findings"])
    text = " ".join(line.text.casefold() for page in result.pages for line in page.lines)
    text = " ".join(text.replace(" | ", " ").split())
    medicine = Counter((label(row["medicine"]["text"]) if row["medicine"] else "",
                        label(row["strength"]["text"]) if row["strength"] else "") for row in document["prescription_entries"])
    return rows, medicine, text


def ocr(engine, *, batch_only=False, named_case=None):
    os.environ.update(EZCARE_TESSERACT_PATH=str(config.OCR), EZCARE_OCR_ENGINE=engine,
                      EZCARE_OCR_ASSETS=str(config.KNOWLEDGE))
    cases = (("batch", ("clean", "low_contrast", "blurred")),) if batch_only else (
        ("clean", ("clean",)), ("rotated", ("rotated",)), ("blurred", ("blurred",)),
        ("low_contrast", ("low_contrast",)), ("two_columns", ("two_columns",)),
        ("cursive_type", ("cursive_type",)), ("prescription", ("prescription",)),
        ("scanned_pdf", ("low_contrast", "blurred", "clean")),
    )
    if named_case:
        cases = tuple(case for case in cases if case[0] == named_case)
        if not cases:
            raise ValueError("Unknown OCR case.")
    output = []
    with tempfile.TemporaryDirectory() as folder:
        for name, variants in cases:
            content = PRESCRIPTION if name == "prescription" else TABLE
            images = [picture(content, variant) for variant in variants]
            pdf = len(images) > 1
            target = Path(folder) / (name + (".pdf" if pdf else ".png"))
            fixed_date = time.gmtime(0)
            images[0].save(target, save_all=pdf, append_images=images[1:] if pdf else [],
                           creationDate=fixed_date, modDate=fixed_date)
            expected = Counter(GOLD * (len(images) if name != "two_columns" else 2)) if name != "prescription" else Counter()
            expected_medicine = Counter({("examplemed", "10mg"): 1}) if name == "prescription" else Counter()
            start = time.perf_counter()
            try:
                result = extract(target, "application/pdf" if pdf else "image/png")
            except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as failure:
                elapsed = time.perf_counter() - start
                output.append(dict(name=name, seconds=round(elapsed, 4), error=type(failure).__name__,
                                   sha256=digest(target.read_bytes()), pages=[], expected=sum(expected.values()),
                                   rows=0, names=0, values=0, units=0, ranges=0, false_rows=0, medicines=0,
                                   expected_medicines=sum(expected_medicine.values()), cer=1, wer=1))
                continue
            elapsed = time.perf_counter() - start
            rows, medicine, observed = transcription(result)
            text = " ".join(" ".join(content * (2 if name == "two_columns" else len(images))).casefold().split())

            def count_columns(indexes):
                target = Counter()
                actual = Counter()
                for source, dest in ((expected, target), (rows, actual)):
                    for row, n in source.items():
                        if all(row[i] for i in indexes):
                            dest[tuple(row[i] for i in indexes)] += n
                return sum((target & actual).values())

            output.append(dict(name=name, sha256=digest(target.read_bytes()), seconds=round(elapsed, 4),
                               pages=[p.method for p in result.pages], expected=sum(expected.values()),
                               rows=sum((rows & expected).values()), names=count_columns((0,)),
                               values=count_columns((0, 1)), units=count_columns((0, 2)), ranges=count_columns((0, 3)),
                               false_rows=sum((rows - expected).values()),
                               medicines=sum((medicine & expected_medicine).values()),
                               expected_medicines=sum(expected_medicine.values()),
                               cer=round(distance(text, observed) / len(text), 4),
                               wer=round(distance(text.split(), observed.split()) / len(text.split()), 4)))
    return output


def summarize(payload):
    cases = payload.get("rag", {}).get("cases", [])
    result = {}
    scored = []
    for case in cases:
        if not case["labels"]:
            continue
        hits = case["hits"]
        found = set(index for label_hits in hits for index in label_hits)
        covered, gains = set(), []
        for label_hits in hits:
            matched = set(label_hits)
            gains.append(bool(matched - covered))
            covered.update(matched)
        ideal = sum(1 / math.log2(i + 2) for i in range(case["labels"]))
        scored.append(dict(precision_at_3=sum(bool(x) for x in hits) / 3, recall_at_3=len(found) / case["labels"],
                           mrr=next((1 / (i + 1) for i, x in enumerate(hits) if x), 0),
                           ndcg_at_3=sum(gain / math.log2(i + 2) for i, gain in enumerate(gains)) / ideal))
    if scored:
        result["rag"] = {key: round(statistics.mean(row[key] for row in scored), 4) for key in scored[0]}
        result["rag"].update(cold_seconds=cases[0]["seconds"], warm_median_seconds=round(statistics.median(
            row["seconds"] for row in cases[1:]), 4), citation_integrity=sum(sum(row["integrity"]) for row in cases),
            citation_count=sum(len(row["integrity"]) for row in cases),
            evidence_term_matches=sum(sum(row["grounded"]) for row in cases),
            unsupported_returns=sum(bool(row["hits"]) for row in cases if not row["labels"]),
            literal_opposition_detected=payload["rag"]["literal_opposition_detected"])
    for key in ("ocr", "batch"):
        rows = payload.get(key, [])
        if rows:
            result[key] = {field: sum(row[field] for row in rows) for field in
                           ("rows", "names", "values", "units", "ranges", "false_rows", "expected", "medicines", "expected_medicines")}
            result[key].update(median_seconds=round(statistics.median(row["seconds"] for row in rows), 4),
                               cer=round(statistics.mean(row["cer"] for row in rows), 4),
                               wer=round(statistics.mean(row["wer"] for row in rows), 4),
                               failed=sum("error" in row for row in rows))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--only", choices=("rag", "ocr", "batch"))
    parser.add_argument("--case", help="Run one named case with --only ocr.")
    args = parser.parse_args()
    if args.case and args.only != "ocr":
        parser.error("--case requires --only ocr.")
    payload = {}
    if args.only in (None, "rag"):
        payload["rag"] = rag()
        args.output.write_text(json.dumps({**payload, "summary": summarize(payload)}, indent=2) + "\n", encoding="utf-8")
    if args.only in (None, "ocr"):
        payload["ocr"] = ocr("auto", named_case=args.case)
        args.output.write_text(json.dumps({**payload, "summary": summarize(payload)}, indent=2) + "\n", encoding="utf-8")
    if args.only in (None, "batch"):
        payload["batch"] = ocr("paddle", batch_only=True)
    payload["summary"] = summarize(payload)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload["summary"]))


if __name__ == "__main__":
    main()
