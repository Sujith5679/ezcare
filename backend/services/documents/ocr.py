"""Replaceable local OCR adapter. No downloads, networking or clinical inference.

Tesseract word scores are engine scores, not calibrated medical correctness. Boxes
are mapped back to original image/rendered-page pixels after preprocessing.
"""

import csv
import io
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Protocol

from .limits import DocumentError, MAX_PAGES, OCR_EDGE, check_dimensions

def table_groups(groups):
    """Split repeated complete headers only across an empty geometric gutter."""
    cuts = []
    for words in groups.values():
        ordered = sorted(words, key=lambda w: int(w["left"]))
        heads = [
            i
            for i, w in enumerate(ordered)
            if w["text"].casefold() in {"test", "analyte", "जांच", "जाँच", "परीक्षण", "பரிசோதனை"}
        ]
        for a, b in zip(heads, heads[1:], strict=False):
            labels = {w["text"].casefold() for w in ordered[a:b]}
            if not labels.intersection({"result", "value", "परिणाम", "முடிவு"}) or not labels.intersection(
                {"unit", "units", "इकाई", "அலகு"}
            ):
                continue
            left = int(ordered[b - 1]["left"]) + int(ordered[b - 1]["width"])
            right = int(ordered[b]["left"])
            if right - left >= 40:
                cuts.append((left + right) / 2)
    cuts = sorted(set(cuts))[:2]
    cuts = [
        cut
        for cut in cuts
        if not any(
            int(w["left"]) < cut < int(w["left"]) + int(w["width"])
            for words in groups.values()
            for w in words
        )
    ]
    if not cuts:
        return groups, False
    split = defaultdict(list)
    for key, words in groups.items():
        for word in words:
            column = sum(int(word["left"]) >= cut for cut in cuts)
            split[(column, *key)].append(word)
    return dict(sorted(split.items())), True


def table_header(words):
    labels = {word["text"].casefold().strip("|:") for word in words}
    return (bool(labels & {"test", "analyte", "parameter", "investigation", "जांच", "जाँच", "परीक्षण", "பரிசோதனை"})
            and bool(labels & {"result", "results", "value", "परिणाम", "முடிவு"})
            and bool(labels & {"unit", "units", "इकाई", "அலகு"})
            and bool(labels & {"range", "interval", "reference", "संदर्भ", "குறிப்பு", "வரம்பு"}))


def align_table_lines(groups):
    """Restore horizontal rows when segmentation has read down table columns."""
    fragments = []
    for words in groups.values():
        height = median(int(word["height"]) for word in words)
        centre = median(int(word["top"]) + int(word["height"]) / 2 for word in words)
        fragments.append((centre, height, words))
    rows = []
    for centre, height, words in sorted(fragments, key=lambda fragment: fragment[0]):
        if not rows or centre - rows[-1][0] > max(3, min(rows[-1][1], height) * .60):
            rows.append((centre, height, list(words)))
        else:
            rows[-1][2].extend(words)
    aligned = {(1, 1, index): row[2] for index, row in enumerate(rows, 1)}
    return aligned if any(table_header(words) for words in aligned.values()) else groups


class OCRAdapter(Protocol):
    def image(self, image, number: int) -> dict: ...


def executable():
    explicit = os.environ.get("EZCARE_TESSERACT_PATH")
    if explicit:
        return Path(explicit)
    root = Path(__file__).resolve().parents[3]
    receipt = root / "local-data/ocr/installation.json"
    if receipt.is_file():
        path = (root / json.loads(receipt.read_text(encoding="utf-8"))["engine_path"]).resolve()
        if path.is_relative_to((root / "local-data/ocr").resolve()) and path.is_file():
            return path
    found = shutil.which("tesseract")
    return Path(found) if found else None


class TesseractOCR:
    def __init__(self, language=None, *, high_contrast_table=False):
        self.binary = executable()
        if self.binary is None:
            raise DocumentError("ocr_unavailable")
        # Explicit installed languages only. No language or model auto-download.
        self.language = language or os.environ.get("EZCARE_OCR_LANGUAGES", "eng")
        if not re.fullmatch(r"(?:eng|hin|tam)(?:\+(?:eng|hin|tam))?", self.language):
            raise ValueError("OCR language not allowlisted")
        self.environment = {**os.environ, "OMP_THREAD_LIMIT": "1", "OMP_NUM_THREADS": "1"}
        self.high_contrast_table = high_contrast_table

    def run(self, image, *options, timeout=8):
        result = subprocess.run(
            [str(self.binary), str(image), "stdout", *options],
            env=self.environment,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        if b"traineddata" in result.stderr and b"Error opening data file" in result.stderr:
            raise DocumentError("ocr_language")
        if result.returncode or len(result.stdout) > 1_200_000:
            raise ValueError("Bounded local OCR failed")
        return result.stdout.decode("utf-8")

    def orientation(self, image, home):
        width, height = image.size
        rotation = 0
        orientation_probe = False
        raw = home / "source.png"
        image.save(raw)
        # Orientation is accepted only when the engine supplies a meaningful score.
        try:
            osd = self.run(raw, "--psm", "0", "-l", "osd")
            angle = re.search(r"Rotate:\s*(\d+)", osd)
            confidence = re.search(r"Orientation confidence:\s*([\d.]+)", osd)
            if (
                angle
                and confidence
                and float(confidence[1]) >= 5
                and int(angle[1]) in (0, 90, 180, 270)
            ):
                rotation = int(angle[1])
        except (ValueError, subprocess.TimeoutExpired):
            pass
        # Short portrait pages can have insufficient OSD text. Compare only
        # genuine engine word scores across bounded quarter-turn probes;
        # ambiguous/low-score results leave orientation unchanged.
        if rotation == 0 and height > width * 1.2:
            scores = []
            for candidate in (0, 90, 270):
                probe = home / ("probe-" + str(candidate) + ".png")
                image.rotate(-candidate, expand=True).save(probe)
                try:
                    data = csv.DictReader(
                        io.StringIO(
                            self.run(probe, "-l", self.language, "--psm", "11", "-c", "tessedit_create_tsv=1", timeout=2)
                        ),
                        delimiter="\t",
                    )
                    words = [
                        r
                        for r in data
                        if r.get("level") == "5"
                        and sum(c.isalpha() for c in r.get("text", "")) >= 2
                        and 0 <= float(r["conf"]) <= 100
                    ]
                    score = (
                        sum(float(w["conf"]) for w in words) / len(words) if len(words) >= 4 else 0
                    )
                    scores.append((score, candidate))
                except (ValueError, subprocess.TimeoutExpired):
                    scores.append((0, candidate))
            best = sorted(scores, reverse=True)
            if best[0][1] and best[0][0] >= 70 and best[0][0] - best[1][0] >= 10:
                rotation = best[0][1]
                orientation_probe = True
        return rotation, orientation_probe

    def image(self, image, number, *, temp_parent=None):
        from PIL import Image, ImageFilter, ImageOps

        started = time.monotonic()
        timings = {}
        check_dimensions(*image.size)
        has_exif_rotation = image.getexif().get(274, 1) != 1
        image = ImageOps.exif_transpose(image).convert("RGB")
        original = image.size
        edge = 3250 if self.high_contrast_table else OCR_EDGE
        image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
        width, height = image.size
        skew = 0.0
        with tempfile.TemporaryDirectory(prefix="ocr-", dir=temp_parent) as home:
            home = Path(home)
            rotation, orientation_probe = self.orientation(image, home)
            timings["orientation"] = round((time.monotonic() - started) * 1000, 2)
            before_preprocess = time.monotonic()
            oriented = image.rotate(-rotation, expand=True)
            scale = min(2, 1400 / max(oriented.size)) if max(oriented.size) < 1400 else 1
            if scale > 1:
                oriented = oriented.resize(
                    tuple(round(v * scale) for v in oriented.size), Image.Resampling.LANCZOS
                )
            grayscale = ImageOps.autocontrast(ImageOps.grayscale(oriented))
            if self.high_contrast_table:
                grayscale = grayscale.point(lambda pixel: 255 if pixel >= 130 else 0)
            else:
                grayscale = grayscale.filter(ImageFilter.MedianFilter(3))
                skew = float(deskew_angle(grayscale))
                if skew:
                    grayscale = grayscale.rotate(skew, resample=Image.Resampling.BICUBIC, fillcolor=255)
            path = home / "prepared.png"
            grayscale.save(path, dpi=(300, 300))
            timings["preprocessing"] = round((time.monotonic() - before_preprocess) * 1000, 2)
            before_recognition = time.monotonic()
            def recognize(psm):
                rows = csv.DictReader(
                    io.StringIO(self.run(path, "-l", self.language, "--oem", "1", "--psm", psm,
                                         "-c", "tessedit_create_tsv=1")), delimiter="\t",
                )
                grouped = defaultdict(list)
                for row in rows:
                    if row.get("level") == "5" and row.get("text", "").strip():
                        grouped[(int(row["block_num"]), int(row["par_num"]), int(row["line_num"]))].append(row)
                confidence = [float(w["conf"]) for line in grouped.values() for w in line if 0 <= float(w["conf"]) <= 100]
                mean = sum(confidence) / len(confidence) / 100 if confidence else None
                return grouped, mean

            groups, page_score = recognize("3")
            retried = False
            split_header = table_header(word for words in groups.values() for word in words) and not any(
                table_header(words) for words in groups.values()
            )
            aligned = False
            if split_header and (self.high_contrast_table or self.language != "eng"):
                combined = align_table_lines(groups)
                aligned = combined is not groups
                groups = combined
                split_header = not aligned
            if split_header or len(groups) <= 3 or (page_score is not None and page_score < .76):
                dense_layout, score = recognize("6")
                # Select a whole transcription, never stitch competing OCR values.
                useful = any(table_header(words) for words in dense_layout.values()) if split_header else len(dense_layout) > len(groups)
                if (useful and score is not None
                        and score >= max(.65, (page_score or 0) - .12)):
                    groups, page_score, retried = dense_layout, score, True
            timings["recognition"] = round((time.monotonic() - before_recognition) * 1000, 2)
            groups, split_tables = table_groups(groups)
            lines = []

            def back(x, y):
                # Invert deskew around the unchanged oriented canvas centre.
                if skew:
                    a = math.radians(skew)
                    cx = grayscale.width / 2
                    cy = grayscale.height / 2
                    dx, dy = x - cx, y - cy
                    x = cx + math.cos(a) * dx - math.sin(a) * dy
                    y = cy + math.sin(a) * dx + math.cos(a) * dy
                x, y = x / scale, y / scale
                if rotation == 90:
                    x, y = y, height - x
                elif rotation == 180:
                    x, y = width - x, height - y
                elif rotation == 270:
                    x, y = width - y, x
                x, y = x * original[0] / width, y * original[1] / height
                return max(0, min(original[0], x)), max(0, min(original[1], y))

            for key, words in groups.items():
                block = key[-3]
                words.sort(key=lambda w: int(w["left"]))
                text = ""
                output = []
                for word in words:
                    x, y, w, h = (int(word[k]) for k in ("left", "top", "width", "height"))
                    # Keep geometry-derived column gaps; all recognized characters
                    # remain literal and independently located in this reconstructed line.
                    previous = output[-1]["processed_right"] if output else None
                    separator = (
                        "   "
                        if previous is not None and x - previous > max(18, h * 1.4)
                        else " "
                        if text
                        else ""
                    )
                    text += separator
                    start = len(text)
                    text += word["text"]
                    corners = [
                        back(px, py) for px, py in ((x, y), (x + w, y), (x, y + h), (x + w, y + h))
                    ]
                    left = min(c[0] for c in corners)
                    top = min(c[1] for c in corners)
                    right = max(c[0] for c in corners)
                    bottom = max(c[1] for c in corners)
                    confidence = float(word["conf"])
                    output.append(
                        {
                            "text": word["text"],
                            "bbox": (left, top, right - left, bottom - top),
                            "confidence": confidence / 100 if 0 <= confidence <= 100 else None,
                            "start": start,
                            "end": len(text),
                            "block": block,
                            "layout_x": x,
                            "processed_right": x + w,
                        }
                    )
                for word in output:
                    word.pop("processed_right")
                if len(text) > 2000 or len(lines) >= 500:
                    raise ValueError("OCR line budget exceeded")
                lines.append({"text": text, "words": output})
            timings["total"] = round((time.monotonic() - started) * 1000, 2)
            return {
                "number": number,
                "method": "tesseract_ocr",
                "confidence": page_score,
                "confidence_source": "tesseract_word_score",
                "coordinate_space": "exif_normalized_pixels"
                if has_exif_rotation
                else "original_image_pixels",
                "width": original[0],
                "height": original[1],
                "rotation": rotation,
                "deskew": skew,
                "language": self.language,
                "preprocessing": [
                    "exif_orientation",
                    *(["bounded_photo_downscale"] if original != (width, height) else []),
                    "grayscale",
                    "autocontrast",
                    *(["binary_table_page"] if self.high_contrast_table else ["median_filter", "bounded_deskew"]),
                    *(["geometry_aligned_table_rows"] if aligned else []),
                    "bounded_small_text_upscale",
                    *(["alternate_page_segmentation"] if retried else []),
                    *(["bounded_orientation_word_score_probe"] if orientation_probe else []),
                    *(["repeated_header_gutter_split"] if split_tables else []),
                ],
                "timings_ms": timings,
                "lines": lines,
            }


def deskew_angle(grayscale, angles=(-5, -4, -2, 0, 2, 4, 5)):
    from PIL import Image

    thumb = grayscale.copy()
    thumb.thumbnail((650, 650))
    scores = []
    for angle in angles:
        sample = thumb.rotate(angle, resample=Image.Resampling.BILINEAR, fillcolor=255)
        margin = round(min(sample.size) * 0.06)
        rows = sample.crop((margin, margin, sample.width-margin, sample.height-margin))
        values = rows.resize((1, rows.height), Image.Resampling.BOX).tobytes()
        scores.append((sum((b-a) ** 2 for a, b in zip(values, values[1:], strict=False)), angle))
    best, angle = max(scores)
    baseline = next(score for score, candidate in scores if candidate == 0)
    return angle if best > 1.13 * baseline else 0


def image_pages(path, kind, adapter=None, numbers=None, render_factor=1.0):
    from PIL import Image

    adapter = adapter or TesseractOCR()
    if kind == "image":
        with Image.open(path) as image:
            # Decode only after dimensions are checked; reject decompression bombs.
            check_dimensions(*image.size)
            return [adapter.image(image, 1, temp_parent=path.parent)]
    import pypdfium2 as pdfium

    pages = []
    with pdfium.PdfDocument(str(path)) as document:
        if not 1 <= len(document) <= MAX_PAGES:
            raise ValueError("Page limit")
        for index in range(len(document)):
            if numbers is not None and index + 1 not in numbers:
                continue
            pages.append(ocr_pdf_page(document, index, adapter, path.parent, render_factor))
    return pages


def ocr_pdf_page(document, index, adapter, parent, render_factor=1.0):
    from contextlib import closing

    with closing(document[index]) as page:
        scale = min(2.5, 2500 / max(page.get_size())) * render_factor
        with closing(page.render(scale=scale, draw_annots=False)) as bitmap:
            result = adapter.image(bitmap.to_pil(), index + 1, temp_parent=parent)
            result["coordinate_space"] = "rendered_page_pixels"
            return result
