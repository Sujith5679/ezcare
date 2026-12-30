"""Gated child process for actual extraction, bounded by the parent process job/deadline."""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .limits import DocumentError, MAX_PAGES, UPLOAD_BYTES, check_dimensions, document_type


def table_rows(page):
    from .analysis import NUMBER, fields
    from .contracts import Extraction

    parsed = Extraction.model_validate({"sha256": "", "pages": [page]})
    findings = fields(parsed)[0]
    numeric = sum(bool(row.value and row.unit and re.fullmatch(NUMBER, row.value.text)) for row in findings)
    return numeric, len(findings)


def looks_tabular(page):
    text = " ".join(line["text"] for line in page["lines"])
    return bool(re.search(r"\b(?:test|analyte|parameter)\b", text, re.I)
                and re.search(r"\b(?:result|value)\b", text, re.I)
                and re.search(r"\b(?:unit|reference)\b", text, re.I))


def intact_ranges(page):
    from .analysis import NUMBER, fields
    from .contracts import Extraction

    if not looks_tabular(page):
        return 0
    parsed = Extraction.model_validate({"sha256":"","pages":[page]})
    interval = re.compile(rf"(?:{NUMBER}\s*(?:-|–|−|to)\s*{NUMBER}|(?:[<>]=?|[≤≥])\s*{NUMBER})",re.I)
    count = 0
    for row in fields(parsed)[0]:
        if row.value and row.unit and row.reference_range and re.fullmatch(NUMBER,row.value.text):
            literal = row.reference_range.text.removesuffix(" "+row.unit.text).strip()
            count += bool(interval.fullmatch(literal))
    return count


def paddle(path, kind, numbers):
    from .ocr import image_pages
    from .paddle_ocr import PaddleOCR

    with PaddleOCR() as adapter:
        return image_pages(path, kind, adapter, numbers)


def uncertain_table(page):
    if not looks_tabular(page):
        return False
    numeric, total = table_rows(page)
    has_ranges = any(re.search(r"\b(?:reference range|reference interval|ref\.? range)\b",line["text"],re.I) for line in page["lines"])
    return not numeric or numeric < total or (has_ranges and intact_ranges(page) < numeric)


def review_fallback(path, kind, pages):
    uncertain = [page for page in pages if len(page["lines"]) < 2
                 or (page.get("confidence") is not None and page["confidence"] < .78)
                 or uncertain_table(page)]
    # Check the most recoverable table layouts first. With a bounded three-page
    # scanned table, one recognizer can cross-check all pages in the same worker.
    tabular_bundle = kind == "pdf" and len(pages) <= 3 and all(looks_tabular(page) for page in pages)
    if kind == "pdf":
        uncertain.sort(key=lambda page: (looks_tabular(page),table_rows(page)[0]) if "method" in page else (False,0),
                       reverse=True)
    uncertain = uncertain[:3 if tabular_bundle else 2]
    if not uncertain:
        return
    try:
        alternate = {page["number"]: page for page in paddle(path, kind, {page["number"] for page in uncertain})}
    except (ValueError, OSError, subprocess.TimeoutExpired, ImportError, RuntimeError):
        alternate = {}
    for page in uncertain:
        candidate = alternate.get(page["number"])
        if candidate is None:
            page["review_notes"] = ("Review this low-confidence page against the original.",)
            continue
        original_text = [line["text"] for line in page["lines"]]
        alternative_text = [line["text"] for line in candidate["lines"]]
        original_rows, _ = table_rows(page)
        alternate_rows, _ = table_rows(candidate)
        original_ranges, alternate_ranges = intact_ranges(page), intact_ranges(candidate)
        fuller = (alternate_rows > original_rows and alternate_ranges >= original_ranges
                  or alternate_rows >= original_rows and alternate_ranges > original_ranges)
        if (alternative_text and not original_text) or (
            alternate_rows >= 2 and fuller and (candidate.get("confidence") or 0) >= .86
        ):
            replacement = {**candidate, "alternate_lines": tuple(original_text[:24]),
                           "review_notes": ("PaddleOCR supplied additional text. Verify every value against the original.",)}
            pages[pages.index(page)] = replacement
        elif alternative_text and original_text != alternative_text:
            page["review_notes"] = ("OCR engines produced different text. Check both against the original.",)
            page["alternate_lines"] = tuple(alternative_text[:24])
        else:
            page["review_notes"] = ("Review this low-confidence page against the original.",)

    # A bounded alternate render can recover literal text from a scan whose
    # grayscale pass confused the pixels around decimal points or slashed zeros.
    if kind == "pdf":
        unresolved = next((page for page in pages if uncertain_table(page)), None)
        if unresolved:
            from .ocr import TesseractOCR, image_pages

            number = unresolved["number"]
            numeric, total = table_rows(unresolved)
            ranges = intact_ranges(unresolved)
            for binary, scale in ((True, 1.3), (False, .65)):
                try:
                    candidates = image_pages(path, kind, TesseractOCR(high_contrast_table=binary),
                                             numbers={number}, render_factor=scale)
                except (ValueError, OSError, subprocess.TimeoutExpired, ImportError, RuntimeError):
                    continue
                improved = candidates[0]
                next_numeric, next_total = table_rows(improved)
                next_ranges = intact_ranges(improved)
                if (next_total >= total and next_numeric >= numeric and next_ranges >= ranges
                        and (next_numeric > numeric or next_ranges > ranges)
                        and (improved.get("confidence") or 0) >= .72):
                    pages[pages.index(unresolved)] = {
                        **improved, "alternate_lines": tuple(line["text"] for line in unresolved["lines"][:24]),
                        "review_notes": ("An alternate scan pass recovered more table structure. Check the values against the original.",),
                    }
                    break


def native(path, kind, numbers=None):
    # Select the replaceable open-source adapter when installed. An unavailable
    # dependency falls back to Windows; invalid/failed OCR remains an explicit error.
    from .ocr import executable, image_pages

    engine = os.environ.get("EZCARE_OCR_ENGINE", "auto")
    if engine == "paddle":
        return paddle(path, kind, numbers)
    if engine != "windows" and executable() is not None:
        try:
            pages = image_pages(path, kind, numbers=numbers)
            if engine == "auto":
                review_fallback(path, kind, pages)
            return pages
        except ImportError:
            # Missing optional local decoding/rendering dependencies may use the
            # installed Windows adapter. Invalid documents and timeouts fail closed.
            pass
    if os.name != "nt":
        raise DocumentError("ocr_unavailable")
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(Path(__file__).with_name("windows_extract.ps1")),
            "-InputPath",
            str(path),
            "-Kind",
            kind,
        ],
        capture_output=True,
        timeout=25,
        check=True,
    )
    if len(result.stdout) > 1_500_000:
        raise ValueError("OCR output budget exceeded")
    return json.loads(result.stdout.decode("utf-8-sig"))["pages"]


def extract(path, mime):
    raw = path.read_bytes()
    if len(raw) > UPLOAD_BYTES:
        raise DocumentError("invalid_document")
    if mime != "text/plain" and document_type(raw) != mime:
        raise DocumentError("invalid_document")
    if mime == "text/plain":
        text = raw.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError("Invalid text")
        pages = [
            {
                "number": 1,
                "method": "plain_text",
                "lines": [{"text": line} for line in text.splitlines()],
            }
        ]
    elif mime == "application/pdf":
        reader = PdfReader(path, strict=True)
        if reader.is_encrypted:
            raise DocumentError("pdf_protected")
        if not 1 <= len(reader.pages) <= MAX_PAGES:
            raise DocumentError("pdf_pages")
        root = reader.trailer["/Root"]
        if any(name in root for name in ("/OpenAction", "/AA", "/AcroForm", "/Names")):
            raise DocumentError("pdf_active")
        pages, needs_ocr = [], []
        for number, page in enumerate(reader.pages, 1):
            if "/AA" in page or "/Annots" in page:
                raise DocumentError("pdf_active")
            text = page.extract_text(extraction_mode="layout") or ""
            pages.append(
                {
                    "number": number,
                    "method": "embedded_pdf_text",
                    "lines": [{"text": line} for line in text.splitlines()],
                }
            )
            if not text.strip() or (len("".join(text.split())) < 35 and page.images):
                needs_ocr.append(number)
        if needs_ocr:
            scanned = {p["number"]: p for p in native(path, "pdf", set(needs_ocr))}
            pages = [scanned[p["number"]] if p["number"] in needs_ocr else p for p in pages]
    elif mime in {"image/png", "image/jpeg"}:
        # Header dimensions are checked before native bitmap allocation.
        if mime == "image/png":
            width, height = int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
            check_dimensions(width, height)
        pages = native(path, "image")
    else:
        raise ValueError("Unsupported type")
    from .contracts import Extraction

    return Extraction.model_validate({"sha256": hashlib.sha256(raw).hexdigest(), "pages": pages})


def main():
    if os.name == "posix":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
        resource.setrlimit(resource.RLIMIT_CPU, (40, 40))
        resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024**2, 16 * 1024**2))
    # Parent attaches the process-tree memory/kill boundary before permitting parsing.
    if sys.stdin.buffer.readline(16) != b"run\n":
        return
    try:
        value = extract(Path(sys.argv[1]), sys.argv[2])
        sys.stdout.buffer.write(value.model_dump_json().encode("utf-8"))
    except Exception as error:
        code = (
            error.code if isinstance(error, DocumentError) else
            "invalid_document" if isinstance(error, PdfReadError) or type(error).__name__ in {"UnidentifiedImageError", "DecompressionBombError"} else
            "ocr_timeout" if isinstance(error, subprocess.TimeoutExpired) else
            "ocr_unavailable" if isinstance(error, ImportError) else "ocr_failure"
        )
        sys.stdout.write(json.dumps({"error": code}))
        sys.exit(1)


if __name__ == "__main__":
    main()
