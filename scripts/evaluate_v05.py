"""Additional Track B engineering fixtures. The V0.4.2 benchmarks run separately."""
import argparse
import asyncio
import io
import json
import os
import re
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont, features

from backend.agents.care_chat import classify_node
from backend.agents.safety import EMERGENCY, normalized
from backend.rag.retrieval import education, opposing_pair
from backend.services.documents.analysis import fields
from backend.services.documents.limits import DocumentError
from backend.services.documents.pipeline import extract
from backend.services.documents.vision import compare_photo
from backend.services.speech import available_dictation, powershell, windows_dictation, windows_voice
from scripts.evaluate_v02 import GOLD, TABLE, picture, transcription


async def intents():
    cases = (
        ("i01", "patient", "Open my lab results and read my medication list and check my notifications",
         {}, ["report", "medications", "notification"]),
        ("i02", "patient", "Don't cancel my appointment; show my upcoming visits", {}, ["appointments"]),
        ("i03", "patient", "When is my next visit?", {}, ["appointments"]),
        ("i04", "patient", "इसके बारे में धन्यवाद", {"intent": "directory"}, []),
        ("i05", "patient", "इसे समझाएँ", {"intent": "report_view", "document": "fictional"}, ["report_view"]),
        ("i06", "patient", "எனது குடும்ப விவரங்களைக் காட்டு", {}, ["family"]),
        ("i07", "patient", "और दिखाओ", {"intent": "notification"}, ["notification"]),
        ("i08", "patient", "Schedule a reminder and book an appointment", {}, ["reminder", "book"]),
        ("i09", "guest", "Write a short poem about a paper boat", {}, []),
        ("i10", "doctor", "Show clinic availability and show shared lab results", {}, ["availability", "report"]),
        ("i11", "patient", "Show the latest", {"intent": "cancel"}, []),
        ("i12", "guest", "மூச்சு விட முடியவில்லை", {}, ["emergency"]),
    )
    results = []
    for name, role, text, previous, expected in cases:
        language = "ta" if re.search(r"[\u0b80-\u0bff]", text) else "hi" if re.search(r"[\u0900-\u097f]", text) else "en"
        if EMERGENCY.search(normalized(text)):
            actual = ["emergency"]
        else:
            result = await classify_node(dict(text=text, actor=SimpleNamespace(role=role),
                                              profile=None, previous=previous, language=language))
            actual = [step[0] for step in result["steps"]]
        results.append(dict(id=name, actual=actual, expected=expected, exact=actual == expected))
    return {"exact": sum(row["exact"] for row in results), "total": len(results), "cases": results}


def evidence():
    cases = (
        ("r01", "What is the Tamil term ஆஸ்துமா?", "education", r"asthma|wheez"),
        ("r02", "रक्ताल्पता", "education", r"an[ae]mia"),
        ("r03", "Hypertension guideline", "guideline", r"hypertension|blood pressure"),
        ("r04", "Can glimmerwisp interact with snowquartz?", "interaction", None),
        ("r05", "What about those?", "education", None),
    )
    results = []
    for name, question, purpose, label in cases:
        sources, mode = education(question, purpose=purpose)
        titles = [source["title"] for source in sources]
        passed = any(re.search(label, title, re.I) for title in titles) if label else not titles
        results.append(dict(id=name, passed=passed, mode=mode, titles=titles))
    positive = {"document": "fixture-one", "excerpt": "The fictional result 0.5 is printed on page two."}
    negative = {"document": "fixture-two", "excerpt": "The fictional result 0.5 isn't printed on page two."}
    controls = (
        ("opposition", negative, True),
        ("same_document", {**negative, "document": "fixture-one"}, False),
        ("different_value", {**negative, "excerpt": negative["excerpt"].replace("0.5", "1.5")}, False),
        ("different_scope", {**negative, "excerpt": negative["excerpt"].replace("page two", "page three")}, False),
    )
    for name, second, expected in controls:
        found = bool(opposing_pair([positive, second], {"fictional"}))
        results.append(dict(id=name, passed=found == expected, conflict=found))
    return {"passed": sum(row["passed"] for row in results), "total": len(results), "cases": results}


# Authored pen paths, distinct from the unchanged printed/cursive-font fixtures.
PEN = {
    "0": [(14, 0), (5, 3), (1, 17), (4, 29), (13, 31), (20, 23), (20, 10), (14, 0)],
    "1": [(5, 10), (15, 1), (13, 15), (11, 31)],
    "2": [(1, 9), (6, 3), (15, 1), (19, 7), (16, 14), (7, 23), (2, 31), (19, 29)],
    "3": [(1, 6), (15, 1), (20, 6), (16, 13), (7, 15), (17, 16), (19, 25), (14, 30), (3, 28)],
    "6": [(18, 2), (9, 6), (3, 18), (3, 27), (11, 32), (18, 27), (19, 20), (14, 16), (5, 20)],
    "8": [(11, 15), (3, 10), (5, 2), (15, 1), (20, 8), (13, 15), (5, 20), (2, 27), (8, 32), (16, 30), (21, 24), (15, 18), (11, 15)],
    "9": [(18, 15), (8, 18), (2, 12), (4, 4), (12, 1), (19, 5), (20, 13), (16, 24), (9, 32)],
}


def hand_values():
    image = picture(TABLE, "clean")
    draw = ImageDraw.Draw(image)
    x = 45 + 19 * 17
    for index, (_, value, _, _) in enumerate(GOLD, start=2):
        top = 35 + 75 * index
        draw.rectangle((x - 5, top, x + 130, top + 45), fill="white")
        left = x
        for glyph in value:
            if glyph == ".":
                draw.ellipse((left, top + 28, left + 4, top + 32), fill="#203a66")
                left += 9
            else:
                draw.line([(left + px, top + py) for px, py in PEN[glyph]], fill="#203a66", width=4, joint="curve")
                left += 23
    return image


def indic_table(language):
    labels = (("जाँच", "परिणाम", "इकाई", "संदर्भ सीमा", "ग्लूकोज़") if language == "hi"
              else ("பரிசோதனை", "முடிவு", "அலகு", "குறிப்பு வரம்பு", "குளுக்கோஸ்"))
    if not features.check("raqm") and os.name == "nt":
        script = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$reader = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), [Text.Encoding]::UTF8)
$labels = ConvertFrom-Json ($reader.ReadToEnd())
$image = New-Object System.Drawing.Bitmap(1520, 340)
$canvas = [Drawing.Graphics]::FromImage($image)
$face = New-Object System.Drawing.Font('Nirmala UI', 34)
$output = New-Object System.IO.MemoryStream
try {
    $canvas.Clear([Drawing.Color]::White)
    $columns = @(55, 460, 740, 1070)
    for ($i = 0; $i -lt $columns.Count; $i++) {
        $canvas.DrawString($labels[$i], $face, [Drawing.Brushes]::Black, $columns[$i], 60)
    }
    $body = @($labels[4], '93', 'mg/dL', '70-100')
    for ($i = 0; $i -lt $columns.Count; $i++) {
        $canvas.DrawString($body[$i], $face, [Drawing.Brushes]::Black, $columns[$i], 185)
    }
    $image.Save($output, [Drawing.Imaging.ImageFormat]::Png)
    $bytes = $output.ToArray()
    [Console]::OpenStandardOutput().Write($bytes, 0, $bytes.Length)
} finally {
    $output.Dispose()
    $face.Dispose()
    $canvas.Dispose()
    $image.Dispose()
}
"""
        result = powershell(script, json.dumps(labels, ensure_ascii=False).encode("utf-8"))
        if result and result.returncode == 0:
            with Image.open(io.BytesIO(result.stdout)) as image:
                return image.convert("RGB")
        return None
    font_path = Path(os.environ.get("WINDIR", "")) / "Fonts" / "Nirmala.ttf"
    if not features.check("raqm") or not font_path.exists():
        return None
    font = ImageFont.truetype(str(font_path), 44)
    image = Image.new("RGB", (1520, 340), "white")
    for y, row in ((60, labels[:4]), (185, (labels[4], "93", "mg/dL", "70-100"))):
        draw = ImageDraw.Draw(image)
        for x, word in zip((55, 460, 740, 1070), row, strict=True):
            draw.text((x, y), word, fill="black", font=font)
    return image


async def documents(home):
    phone = Image.new("RGB", (3350, 1750), "#c8c1ad")
    phone.paste(picture(TABLE, "clean").resize((2600, 960)).rotate(-3, expand=True, fillcolor="#e2dbcc"), (210, 190))
    cases = [("phone_rotated", phone.transpose(Image.Transpose.ROTATE_90), "en", "auto"),
             ("pen_tesseract", hand_values(), "en", "tesseract"), ("pen_paddle", hand_values(), "en", "paddle")]
    cases.extend((f"printed_{language}", indic_table(language), language, "tesseract") for language in ("hi", "ta"))
    results = []
    pen_page = None
    pen_lines = set()
    initial = os.environ.get("EZCARE_OCR_ENGINE")
    try:
        for name, image, language, engine in cases:
            if image is None:
                results.append(dict(id=name, error="fixture_font_or_shaping_unavailable"))
                continue
            path = home / f"{name}.jpg"
            image.save(path, quality=83)
            os.environ["EZCARE_OCR_ENGINE"] = engine
            started = perf_counter()
            try:
                document = await extract(path, "image/jpeg", language=language)
                if name == "pen_tesseract":
                    pen_page = document.pages[0].model_dump()
                    pen_lines = {finding.value.line for finding in fields(document)[0] if finding.value}
                rows, _, text = transcription(document)
                expected = [row[1:] for row in GOLD] if language == "en" else [GOLD[0][1:]]
                actual = [row[1:] for row in rows.elements()]
                data = dict(id=name, exact_values_units_ranges=sum(gold in actual for gold in expected),
                            expected=len(expected), actual=list(rows.elements()), text=text,
                            engine=document.pages[0].method, rotation=document.pages[0].rotation)
            except DocumentError as error:
                data = dict(id=name, error=error.code)
            results.append({**data, "seconds": round(perf_counter() - started, 2)})
        photo = home / "pen_tesseract.jpg"
        started = perf_counter()
        agreement = await compare_photo(photo.read_bytes(), GOLD, pen_page, pen_lines)
        return {"cases": results, "medgemma_pen_literal_name_value_unit_matches": agreement,
                "medgemma_pen_expected": len(GOLD), "medgemma_seconds": round(perf_counter() - started, 2)}
    finally:
        if initial is None:
            os.environ.pop("EZCARE_OCR_ENGINE", None)
        else:
            os.environ["EZCARE_OCR_ENGINE"] = initial


def speech(home):
    cases = [("en", "Open my report."), ("en", "Show my appointments."), ("en", "Check my notifications."),
             ("hi", "मेरी रिपोर्ट दिखाएँ।"), ("ta", "எனது அறிக்கையைக் காட்டு.")]
    results = []
    installed = available_dictation()
    for index, (language, phrase) in enumerate(cases):
        audio = windows_voice(phrase, language, 0)
        result = dict(language=language, expected=phrase, wav_bytes=len(audio) if audio else None)
        if audio and language in installed:
            with wave.open(io.BytesIO(audio), "rb") as source:
                samples = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
                times = np.arange(round(len(samples) * 16_000 / source.getframerate()))
                resampled = np.interp(times * source.getframerate() / 16_000, np.arange(len(samples)), samples)
            recording = io.BytesIO()
            with wave.open(recording, "wb") as target:
                target.setparams((1, 2, 16_000, 0, "NONE", "not compressed"))
                target.writeframes(bytes(9600) + resampled.astype("<i2").tobytes() + bytes(16_000))
            data = recording.getvalue()
            if index == 2:
                (home / "spoken-fixture.wav").write_bytes(data)
            observed = windows_dictation(data, language)
            clean = lambda text: " ".join(re.findall(r"\w+", (text or "").casefold()))
            result.update(transcript=observed, exact=clean(observed) == clean(phrase))
        results.append(result)
    return {"installed_dictation_languages": installed, "cases": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--section", required=True, choices=("intents", "evidence", "documents", "speech"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = {
        "intents": lambda: asyncio.run(intents()),
        "evidence": evidence,
        "documents": lambda: asyncio.run(documents(args.output.parent)),
        "speech": lambda: speech(args.output.parent),
    }[args.section]()
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.section}: {args.output}")
