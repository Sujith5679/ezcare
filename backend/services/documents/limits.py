"""Shared admission limits and public, non-document-specific failure codes."""
import os


def limit(name, default, ceiling):
    value = int(os.environ.get(name, default))
    if not 1 <= value <= ceiling:
        raise ValueError(f"{name} must be in the range 1–{ceiling}.")
    return value


MIB = 1024**2
UPLOAD_MIB = limit("EZCARE_REPORT_FILE_MIB", 25, 50)
ATTACHMENT_MIB = limit("EZCARE_REPORT_BATCH_MIB", 50, 75)
UPLOAD_BYTES = UPLOAD_MIB * MIB
ATTACHMENT_BYTES = ATTACHMENT_MIB * MIB
MAX_ATTACHMENTS = 3
MAX_PAGES = limit("EZCARE_REPORT_PAGES", 50, 100)
PDF_SECONDS = limit("EZCARE_REPORT_PDF_SECONDS", 150, 180)
OCR_SECONDS = min(limit("EZCARE_REPORT_OCR_SECONDS", 92, 135), max(1, PDF_SECONDS - 10))
REPORT_WORKERS = limit("EZCARE_REPORT_WORKERS", 2, 4)
MAX_TEXT_CHARS = 240_000
MAX_WIRE_BYTES = 8 * MIB
INPUT_EDGE = 5400
INPUT_PIXELS = 19_000_000
OCR_EDGE = 2600

MESSAGES = {
    "invalid_document": "The file could not be decoded as a complete PDF, PNG, or JPEG. Export it again and retry.",
    "pdf_structure": "The PDF structure is incomplete or invalid. Export a fresh PDF from the original application.",
    "pdf_fonts": "This page has unsupported fonts or text encoding. Check the original or export a flattened copy.",
    "image_dimensions": "The image exceeds the safe pixel limit. Crop or resize the photo so its longest edge is at most 5,400 pixels and it has at most 19 megapixels.",
    "pdf_pages": f"Use a PDF with 1–{MAX_PAGES} pages. Split longer reports and upload the parts separately.",
    "pdf_protected": "This PDF is password-protected. Open it locally and export an unlocked copy you are authorized to share.",
    "pdf_active": "This PDF contains unsupported interactive or active content. Export a static copy from a trusted viewer.",
    "pdf_form": "This interactive form uses unsupported fields. Export a static copy from a trusted viewer.",
    "ocr_unavailable": "The local OCR engine or requested language is unavailable. Verify the installed OCR assets and try again.",
    "ocr_language": "The selected OCR language pack is unavailable. Restore the local language assets or choose another language.",
    "worker_unavailable": "The local extraction worker could not start safely. Restart EzCare and check access to its temporary directory.",
    "worker_busy": "The local reader is processing other documents. Wait for one to finish, then retry.",
    "resource_limit": "The document exceeded the local extraction resource boundary. Split the report into smaller parts.",
    "invalid_output": "The local reader returned an invalid transcription. Export the document again or try smaller sections.",
    "ocr_timeout": "The local reader ran out of time. Try one document at a time or split the PDF into smaller sections.",
    "ocr_failure": "The local reader could not complete extraction. Try another scan or use a PDF with selectable text.",
    "output_limit": "The file has more extracted text than one review can hold. Split it into smaller sections.",
}


class DocumentError(ValueError):
    def __init__(self, code):
        self.code = code if code in MESSAGES else "ocr_failure"
        super().__init__(MESSAGES[self.code])


def check_dimensions(width, height):
    if not (0 < width <= INPUT_EDGE and 0 < height <= INPUT_EDGE and width * height <= INPUT_PIXELS):
        raise DocumentError("image_dimensions")


def document_type(body):
    if body.startswith(b"%PDF-"):
        return "application/pdf"
    if body.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if body.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return None
