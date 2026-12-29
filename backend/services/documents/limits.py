"""Shared admission limits and public, non-document-specific failure codes."""

UPLOAD_BYTES = 8 * 1024**2
MAX_ATTACHMENTS = 3
MAX_PAGES = 6
INPUT_EDGE = 5400
INPUT_PIXELS = 19_000_000
OCR_EDGE = 2600

MESSAGES = {
    "invalid_document": "The file could not be decoded as a complete PDF, PNG, or JPEG. Export it again and retry.",
    "image_dimensions": "The image exceeds the safe pixel limit. Crop or resize the photo so its longest edge is at most 5,400 pixels and it has at most 19 megapixels.",
    "pdf_pages": "Use a PDF with one to six pages. Split longer reports and upload the parts separately.",
    "pdf_protected": "This PDF is password-protected. Open it locally and export an unlocked copy you are authorized to share.",
    "pdf_active": "The PDF contains interactive content. Print it to a new PDF and try the flattened copy.",
    "ocr_unavailable": "The local OCR engine or requested language is unavailable. Verify the installed OCR assets and try again.",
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
