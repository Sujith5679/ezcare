"""Experimental PaddleOCR adapter with original boxes and uncalibrated span scores."""

import json
import math
import os
import queue
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .limits import OCR_EDGE, check_dimensions
from .ocr import TesseractOCR, deskew_angle, executable, table_groups


class PaddleOCR:
    def __init__(self, language=None):
        self.language = language or "eng"
        if self.language != "eng":
            raise ValueError("PaddleOCR language is unavailable.")
        root = Path(__file__).resolve().parents[3]
        self.python = root / "data/paddle-runtime/Scripts/python.exe"
        self.worker = root / "scripts/paddle_ocr_worker.py"
        self.assets = Path(os.environ.get("EZCARE_OCR_ASSETS", root / "data/assets")) / "local-data"
        self.cache = root / "data/paddle-cache"
        if not self.python.is_file():
            raise ValueError("The isolated PaddleOCR runtime is unavailable.")

    def __enter__(self):
        self.process = subprocess.Popen(
            [str(self.python), "-I", str(self.worker), "--stream", self.language, str(self.assets), str(self.cache)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        return self

    def __exit__(self, *_):
        try:
            self.process.stdin.close()
            self.process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        finally:
            self.process.stdout.close()

    def read(self, path, seconds):
        response = queue.Queue(maxsize=1)

        def receive():
            try:
                response.put(self.process.stdout.readline(1_200_001))
            except OSError:
                response.put(b"")

        self.process.stdin.write(json.dumps(str(path)).encode() + b"\n")
        self.process.stdin.flush()
        threading.Thread(target=receive, daemon=True).start()
        try:
            raw = response.get(timeout=seconds)
        except queue.Empty as error:
            raise ValueError("The PaddleOCR page timed out.") from error
        if not raw.endswith(b"\n") or len(raw) > 1_200_000:
            raise ValueError("Bounded PaddleOCR extraction failed.")
        return json.loads(raw)

    def image(self, image, number, *, temp_parent=None):
        from PIL import Image, ImageOps

        start = time.perf_counter()
        exif_rotated = image.getexif().get(274, 1) != 1
        image = ImageOps.exif_transpose(image).convert("RGB")
        original = image.size
        check_dimensions(*original)
        image.thumbnail((OCR_EDGE, OCR_EDGE), Image.Resampling.LANCZOS)
        width, height = image.size
        rotation = 0
        with tempfile.TemporaryDirectory(dir=temp_parent, prefix="paddle-ocr-") as directory:
            folder = Path(directory)
            if height > width * 1.2 and self.language in {"eng", "hin"} and executable():
                rotation, _ = TesseractOCR(self.language).orientation(image, folder)
            prepared = image.rotate(-rotation, expand=True)
            grayscale = ImageOps.grayscale(prepared)
            if image.size != original:
                # Estimate skew from dark strokes on a phone photo, without
                # allowing paper edges and shadows to dominate the projection.
                strokes = ImageOps.autocontrast(grayscale).point(lambda pixel: 0 if pixel < 128 else 255)
                angle = deskew_angle(strokes, (-5, -4, -3, -2, 0, 2, 3, 4, 5))
            else:
                angle = deskew_angle(grayscale)
            if angle:
                prepared = prepared.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor="white")
            path = folder / "prepared.png"
            prepared.save(path)
            recognized = self.read(path, max(1, min(24, 26 - (time.perf_counter() - start))))
        if not isinstance(recognized, list) or len(recognized) > 500:
            raise ValueError("PaddleOCR span budget exceeded.")
        groups = {}
        confidence_scores = []

        def location(px, py):
            if angle:
                a = math.radians(angle)
                cx, cy = prepared.width / 2, prepared.height / 2
                dx, dy = px - cx, py - cy
                px, py = cx + math.cos(a) * dx - math.sin(a) * dy, cy + math.sin(a) * dx + math.cos(a) * dy
            if rotation == 90:
                px, py = py, height - px
            elif rotation == 180:
                px, py = width - px, height - py
            elif rotation == 270:
                px, py = width - py, px
            return (max(0, min(width, px)) * original[0] / width,
                    max(0, min(height, py)) * original[1] / height)

        for row in sorted(recognized, key=lambda item: item["bbox"][1]):
            x1, y1, x2, y2 = row["bbox"]
            if not (0 <= x1 < x2 <= prepared.width and 0 <= y1 < y2 <= prepared.height):
                continue
            text = row["text"].strip()
            confidence = row["confidence"]
            if not text or len(text) > 2000 or not 0 <= confidence <= 1:
                continue
            center = (y1 + y2) / 2
            line = next(
                (key for key in reversed(groups) if abs(key[-1] - center) < (y2 - y1) * 0.45), None
            )
            if line is None:
                line = (0, 0, center)
                groups[line] = []
            corners = [location(x, y) for x, y in ((x1,y1),(x1,y2),(x2,y1),(x2,y2))]
            left, top = min(x for x,y in corners), min(y for x,y in corners)
            box = left, top, max(x for x,y in corners) - left, max(y for x,y in corners) - top
            confidence_scores.append(confidence)
            groups[line].append(
                {
                    "text": text,
                    "confidence": confidence,
                    "bbox": box,
                    "left": x1,
                    "width": x2 - x1,
                }
            )
        groups, split = table_groups(groups)
        lines = []
        for key, row in groups.items():
            text, spans = "", []
            for item in sorted(row, key=lambda word: word["left"]):
                if text:
                    text += "   "
                start_offset = len(text)
                text += item["text"]
                spans.append(
                    {
                        **{field: item[field] for field in ("text", "confidence", "bbox")},
                        "start": start_offset,
                        "end": len(text),
                        "block": key[0],
                        "layout_x": item["left"],
                    }
                )
            if len(text) <= 2000:
                lines.append({"text": text, "words": spans})
        return {
            "number": number,
            "method": "paddle_ocr",
            "confidence": sum(confidence_scores) / len(confidence_scores) if confidence_scores else None,
            "confidence_source": "paddle_recognition_span_score",
            "lines": lines,
            "width": original[0],
            "height": original[1],
            "rotation": rotation,
            "deskew": angle,
            "language": self.language,
            "coordinate_space": "exif_normalized_pixels"
            if exif_rotated
            else "original_image_pixels",
            "preprocessing": [
                "exif_orientation",
                *(["bounded_photo_downscale"] if image.size != original else []),
                *(["bounded_deskew"] if angle else []),
                *(["tesseract_orientation"] if rotation else []),
                *(["repeated_header_gutter_split"] if split else []),
            ],
            "timings_ms": {"total": round((time.perf_counter() - start) * 1000, 2)},
        }
