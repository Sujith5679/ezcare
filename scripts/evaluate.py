"""Compare a fixed engineering retrieval and fictional OCR screen across revisions."""

import argparse
import json
import math
import re
import tempfile
import time
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from backend import config
from backend.rag.retrieval import education
from backend.services.documents.analysis import fields
from backend.services.documents.worker import extract
from backend.sources import digest

# Fixed topic labels for returned titles. This is a lexical proxy for relevance.
CASES = (
    ("hypertension", "education", r"hypertension|blood pressure"),
    ("asthma in children", "education", r"asthma|wheez"),
    ("diabetes monitoring", "education", r"diabet|glyc"),
    ("iron deficiency anemia", "education", r"an[ae]+mia|iron deficiency"),
    ("tuberculosis clinical guideline", "guideline", r"tuberculosis"),
    ("hypertension clinical guideline", "guideline", r"hypertension|blood pressure"),
    ("acetaminophen", "education", r"acetaminophen|paracetamol"),
    ("zebrastone unicorn", "education", None),
)
ROWS = ("Glucose          93         mg/dL     70-100",
        "Haemoglobin      13.2       g/dL      12-16",
        "Creatinine       0.86       mg/dL     0.5-1.2")
EXPECTED = {"glucose": ("93", "mg/dl"), "haemoglobin": ("13.2", "g/dl"), "creatinine": ("0.86", "mg/dl")}
CORE_TEXT = ("SYNTHETIC LAB FIXTURE Test Result Unit Reference Range "
             "DemoAlpha 8.25 demoU 4.00 - 7.00 DemoBeta 0.25 demoU 0.10 - 0.50")


def distance(left, right):
    previous = list(range(len(right) + 1))
    for i, first in enumerate(left, 1):
        current = [i]
        for j, second in enumerate(right, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (first != second)))
        previous = current
    return previous[-1]


def metrics(values, total):
    return {
        "precision_at_3": sum(values) / 3,
        "hit_at_3": int(any(values)),
        "reciprocal_rank": next((1 / i for i, value in enumerate(values, 1) if value), 0),
        "ndcg_lower_bound": sum(value / math.log2(i + 2) for i, value in enumerate(values))
        / sum(1 / math.log2(i + 2) for i in range(total)),
    }


def retrieval():
    output = []
    for query, purpose, expected in CASES:
        start = time.perf_counter()
        sources, mode = education(query, purpose=purpose)
        latency = time.perf_counter() - start
        matches = [bool(expected and re.search(expected, row["title"], re.I)) for row in sources]
        verified = sum(row["url"].startswith("https://") and digest(row["excerpt"].encode()) == row["sha256"]
                       for row in sources)
        output.append(dict(query=query, purpose=purpose, mode=mode, seconds=round(latency, 4),
                           expected_no_hit=expected is None, sources=len(sources), verified=verified,
                           titles=[row["title"] for row in sources],
                           **(metrics(matches, 3) if expected else {})))
    return output


def ocr(engine):
    import os

    os.environ["EZCARE_TESSERACT_PATH"] = str(config.OCR)
    os.environ["EZCARE_OCR_ENGINE"] = engine
    os.environ["EZCARE_OCR_ASSETS"] = str(config.KNOWLEDGE)
    font_path = Path(os.environ.get("WINDIR", "")) / "Fonts/consola.ttf"
    font = ImageFont.truetype(str(font_path), 34) if font_path.exists() else ImageFont.load_default(size=32)
    lines = ("FICTIONAL LAB REPORT", "Test             Result     Unit      Reference range", *ROWS)
    expected = " ".join(" ".join(lines).casefold().split())
    output = []
    with tempfile.TemporaryDirectory() as folder:
        for variant in ("clean", "rotated", "blurred"):
            image = Image.new("RGB", (1400, 480), "white")
            draw = ImageDraw.Draw(image)
            for index, line in enumerate(lines):
                draw.text((45, 40 + index * 74), line, font=font, fill="black")
            if variant == "rotated":
                image = image.rotate(4, fillcolor="white")
            if variant == "blurred":
                image = image.filter(ImageFilter.GaussianBlur(1.4))
            path = Path(folder) / (variant + ".png")
            image.save(path)
            start = time.perf_counter()
            result = extract(path, "image/png")
            duration = time.perf_counter() - start
            observed = " ".join(" ".join(line.text for p in result.pages for line in p.lines).casefold().split())
            observed = observed.replace(" | ", " ")
            found = {f.test_name.text.casefold(): (
                f.value.text if f.value else "", f.unit.text.casefold() if f.unit else ""
            ) for f in fields(result)[0]}
            output.append(dict(variant=variant, engine=result.pages[0].method, seconds=round(duration, 4),
                               cer=round(distance(expected, observed) / len(expected), 4),
                               wer=round(distance(expected.split(), observed.split()) / len(expected.split()), 4),
                               rows=sum(found.get(label) == target for label, target in EXPECTED.items()),
                               values=sum(found.get(label, (None, None))[0] == pair[0] for label, pair in EXPECTED.items()),
                               units=sum(found.get(label, (None, None))[1] == pair[1] for label, pair in EXPECTED.items()),
                               reference_rows=len(EXPECTED)))
    return output


def core_ocr(directory, engine):
    import os

    os.environ.update(EZCARE_TESSERACT_PATH=str(config.OCR), EZCARE_OCR_ENGINE=engine,
                      EZCARE_OCR_ASSETS=str(config.KNOWLEDGE))
    output = []
    for name in ("printed", "rotated", "low_contrast", "noisy", "two_columns"):
        image = directory / (name + ".png")
        with tempfile.TemporaryDirectory() as temp:
            # The OCR worker may create temporary image intermediates next to this copy.
            path = Path(temp) / image.name
            data = image.read_bytes()
            path.write_bytes(data)
            start = time.perf_counter()
            result = extract(path, "image/png")
            seconds = time.perf_counter() - start
        expected = Counter({("DemoAlpha", "8.25"): 1, ("DemoBeta", "0.25"): 1})
        target = CORE_TEXT
        if name == "two_columns":
            expected.update(expected.copy())
            target = " ".join((target, target))
        observed = " ".join(" ".join(line.text for line in result.pages[0].lines).split())
        found = Counter((row.test_name.text, row.value.text) for row in fields(result)[0] if row.value)
        output.append(dict(fixture=name, sha256=digest(data), engine=result.pages[0].method, seconds=round(seconds, 4),
                           numeric_matches=sum((expected & found).values()), numeric_total=sum(expected.values()),
                           cer=round(distance(target, observed) / len(target), 4),
                           wer=round(distance(target.split(), observed.split()) / len(target.split()), 4)))
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--engine", default="auto")
    parser.add_argument("--only", choices=["rag", "ocr"])
    parser.add_argument("--core-fixtures", type=Path)
    args = parser.parse_args()
    output = {}
    if args.core_fixtures:
        output["core_ocr"] = core_ocr(args.core_fixtures, args.engine)
    elif args.only != "ocr":
        output["retrieval"] = retrieval()
    if not args.core_fixtures and args.only != "rag":
        output["ocr"] = ocr(args.engine)
    args.output.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"Evaluation results saved to {args.output}")


if __name__ == "__main__":
    main()
