"""Gated child process for actual extraction, bounded by the parent process job/deadline."""

import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .limits import (DocumentError, MAX_PAGES, MAX_TEXT_CHARS, MAX_WIRE_BYTES, MESSAGES, OCR_SECONDS, UPLOAD_BYTES,
                     check_dimensions, document_type)
from .static_forms import widgets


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
    for line in page["lines"]:
        numeric_words = [word for word in line.get("words", []) if any(char.isdecimal() for char in word["text"])]
        if len(numeric_words) >= 2 and any(word["confidence"] < .75 for word in numeric_words
                                            if word.get("confidence") is not None):
            return True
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


def open_pdf(path):
    repaired = False
    try:
        reader = PdfReader(path, strict=True)
        if reader.is_encrypted:
            raise DocumentError("pdf_protected")
        total = len(reader.pages)
    except PdfReadError as error:
        if not re.search(r"startxref|xref table|xref pointer|eof marker|trailer cannot", str(error), re.I):
            raise DocumentError("pdf_structure") from None
        # Relax structural recovery only. The same active-content and page checks follow.
        try:
            reader = PdfReader(path, strict=False)
            if reader.is_encrypted:
                raise DocumentError("pdf_protected")
            total = len(reader.pages)
        except PdfReadError:
            raise DocumentError("pdf_structure") from None
        repaired = True
    if not 1 <= total <= MAX_PAGES:
        raise DocumentError("pdf_pages")
    return reader, total, repaired


class LayoutWarnings(logging.Handler):
    rotated = False
    encoding = False

    def emit(self, record):
        message = record.getMessage().casefold()
        self.rotated |= "rotated text" in message
        self.encoding |= "font" in message or "encoding" in message


def embedded_page(page, number, form_lines, repaired):
    log = logging.getLogger("pypdf")
    warnings = LayoutWarnings()
    propagates = log.propagate
    log.propagate = False
    log.addHandler(warnings)
    notes = []
    secondary = []
    extraction_failed = False
    try:
        try:
            text = page.extract_text(extraction_mode="layout") or ""
        except (PdfReadError, KeyError, ValueError, TypeError, UnicodeError, NotImplementedError):
            extraction_failed = True
            text = ""
        if warnings.rotated or extraction_failed or warnings.encoding:
            try:
                fallback = page.extract_text(orientations=(90, 180, 270)) if text and warnings.rotated else page.extract_text()
                secondary = [line[:2000] for line in (fallback or "").splitlines() if line.strip()]
            except (PdfReadError, KeyError, ValueError, TypeError, UnicodeError, NotImplementedError):
                secondary = []
    finally:
        log.removeHandler(warnings)
        log.propagate = propagates
    if warnings.rotated:
        notes.append("Rotated glyphs were omitted from the main layout. Check the alternate text and original.")
    if warnings.encoding or extraction_failed or (text and text.count("\ufffd") > 1):
        notes.append(MESSAGES["pdf_fonts"])
    if form_lines:
        notes.append("Static form values were read from field labels. Verify them against the original.")
    if repaired:
        notes.append("The PDF reader recovered its cross-reference structure. Verify the original layout.")
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines and secondary:
        lines, secondary = secondary, []
    result = {"number": number, "method": "embedded_pdf_text", "rotation": page.rotation % 360,
              "lines": [{"text": line} for line in (*lines, *form_lines)],
              "review_notes": tuple(notes), "alternate_lines": tuple(secondary[:24])}
    if warnings.rotated or warnings.encoding or extraction_failed:
        result["status"] = "partial" if result["lines"] else "unreadable"
    return result, sum(len(line.strip()) for line in lines)


def pdf_pages(path, progress):
    reader, total, repaired = open_pdf(path)
    forms = widgets(reader)
    pages, scans = [], []
    for number, page in enumerate(reader.pages, 1):
        rendered, count = embedded_page(page, number, forms.get(number, []), repaired)
        try:
            needs_scan = not rendered["lines"] or (count < 35 and bool(page.images))
        except (PdfReadError, KeyError, TypeError, ValueError, NotImplementedError):
            needs_scan = True
            mark_scan(rendered, "A page resource could not be read from the PDF. The original remains available.")
        if needs_scan:
            scans.append(number)
        pages.append(rendered)
        progress(number, total, "read")
    if scans and total <= 6:
        try:
            recovered = {page["number"]: page for page in native(path, "pdf", set(scans))}
        except (DocumentError, ValueError, OSError, RuntimeError, subprocess.TimeoutExpired):
            if len(scans) == total and not forms:
                raise
            recovered = {}
        for number in scans:
            if number in recovered:
                scanned = recovered[number]
                scanned["lines"].extend({"text": line} for line in forms.get(number, []))
                if forms.get(number):
                    scanned["review_notes"] = (*scanned.get("review_notes", ()), *pages[number - 1]["review_notes"])
                pages[number - 1] = scanned
                progress(number, total, "ocr")
            else:
                page = pages[number - 1]
                page["status"] = "partial" if page["lines"] else "unreadable"
                page["review_notes"] = (*page.get("review_notes", ()), "Image text could not be extracted. Check the original.")
    elif scans:
        # Reuse one page adapter for long documents. Keep successful pages if a
        # later image fails or the document's OCR time budget runs out.
        import pypdfium2
        from .ocr import TesseractOCR, ocr_pdf_page

        deadline = time.monotonic() + OCR_SECONDS
        try:
            adapter = TesseractOCR()
            with pypdfium2.PdfDocument(str(path)) as document:
                if len(document) != total:
                    raise DocumentError("pdf_structure")
                for number in scans:
                    page = pages[number - 1]
                    if time.monotonic() >= deadline:
                        mark_scan(page, "The page was not processed before the OCR time budget expired.", "not_processed")
                        continue
                    try:
                        recovered = ocr_pdf_page(document, number - 1, adapter, path.parent)
                    except (DocumentError, ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                        message = str(error) if isinstance(error, DocumentError) else "Image text could not be read. Check the original."
                        mark_scan(page, message)
                        continue
                    if recovered["lines"]:
                        recovered["lines"].extend({"text": line} for line in forms.get(number, []))
                        recovered["review_notes"] = (*recovered.get("review_notes", ()), *page["review_notes"])
                        pages[number - 1] = recovered
                    else:
                        mark_scan(page, "The rendered page contained no confirmed OCR lines.")
                    progress(number, total, "ocr")
        except (DocumentError, ValueError, OSError, RuntimeError):
            for number in scans:
                if pages[number - 1]["method"] == "embedded_pdf_text":
                    mark_scan(pages[number - 1], "The local OCR adapter or PDF renderer could not open this document.",
                              "not_processed")
    return pages


def mark_scan(page, message, empty="unreadable"):
    page["status"] = "partial" if page["lines"] else empty
    page["review_notes"] = (*page.get("review_notes", ()), message)


def bounded(pages):
    remaining = MAX_TEXT_CHARS
    for page in pages:
        kept = []
        clipped = False
        for line in page["lines"]:
            value = line["text"]
            if not value.strip():
                continue
            if len(kept) == 500 or not remaining:
                break
            limit = min(2000, remaining)
            clipped |= len(value) > limit
            kept.append(line if len(value) <= limit else {"text": value[:limit]})
            remaining -= len(kept[-1]["text"])
        if clipped or len(kept) < sum(
                bool(line["text"].strip()) for line in page["lines"]):
            page["status"] = "partial"
            page["review_notes"] = (*page.get("review_notes", ()), "Some text exceeded the extraction limit. Open the original for the full page.")
        elif page.get("status") is None and not kept:
            page["status"] = "unreadable"
            page["review_notes"] = (*page.get("review_notes", ()), "No readable text was found on this page.")
        page["lines"] = kept
    return pages


def extract(path, mime, progress=lambda *_: None):
    if path.stat().st_size > UPLOAD_BYTES:
        raise DocumentError("invalid_document")
    with path.open("rb") as stream:
        header = stream.read(24)
        stream.seek(0)
        sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
    if mime != "text/plain" and document_type(header) != mime:
        raise DocumentError("invalid_document")
    if mime == "text/plain":
        text = path.read_text(encoding="utf-8-sig")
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
        pages = pdf_pages(path, progress)
    elif mime in {"image/png", "image/jpeg"}:
        # Header dimensions are checked before native bitmap allocation.
        if mime == "image/png":
            width, height = int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")
            check_dimensions(width, height)
        pages = native(path, "image")
    else:
        raise ValueError("Unsupported type")
    from .contracts import Extraction

    return Extraction.model_validate({"sha256": sha256, "pages": bounded(pages)})


def main():
    if os.name == "posix":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
        resource.setrlimit(resource.RLIMIT_CPU, (135, 135))
        resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024**2, 16 * 1024**2))
    # Parent attaches the process-tree memory/kill boundary before permitting parsing.
    if sys.stdin.buffer.readline(16) != b"run\n":
        return
    try:
        def progress(page, total, phase):
            print(f"EZCARE_PAGE {phase} {page} {total}", file=sys.stderr, flush=True)

        value = extract(Path(sys.argv[1]), sys.argv[2], progress)
        output = value.model_dump_json().encode("utf-8")
        if len(output) > MAX_WIRE_BYTES:
            pages = [page.model_copy(update={
                "lines": tuple(line.model_copy(update={"words": ()}) for line in page.lines),
                "review_notes": (*page.review_notes, "Word positions were omitted to keep this report within the review limit."),
            }) for page in value.pages]
            output = value.model_copy(update={"pages": tuple(pages)}).model_dump_json().encode("utf-8")
        if len(output) > MAX_WIRE_BYTES:
            raise DocumentError("output_limit")
        sys.stdout.buffer.write(output)
    except Exception as error:
        code = (
            error.code if isinstance(error, DocumentError) else
            "pdf_structure" if isinstance(error, PdfReadError) else
            "resource_limit" if isinstance(error, MemoryError) else
            "invalid_output" if type(error).__name__ == "ValidationError" else
            "invalid_document" if type(error).__name__ in {"UnidentifiedImageError", "DecompressionBombError"} else
            "ocr_timeout" if isinstance(error, subprocess.TimeoutExpired) else
            "ocr_unavailable" if isinstance(error, ImportError) else "ocr_failure"
        )
        sys.stdout.write(json.dumps({"error": code}))
        sys.exit(1)


if __name__ == "__main__":
    main()
