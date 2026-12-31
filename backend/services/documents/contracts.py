"""Literal report fields and original extraction locations, separate from explanations."""

from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from pydantic import BaseModel, ConfigDict
from .limits import MAX_PAGES, MAX_TEXT_CHARS


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Word(Contract):
    text: str
    bbox: tuple[float, float, float, float] | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    start: int | None = None
    end: int | None = None
    block: int | None = None
    layout_x: float | None = Field(default=None, ge=0)


class Line(Contract):
    text: str = Field(max_length=2000)
    words: tuple[Word, ...] = ()


class Page(Contract):
    number: int = Field(ge=1, le=MAX_PAGES)
    method: Literal["embedded_pdf_text", "plain_text", "windows_ocr", "tesseract_ocr", "paddle_ocr"]
    status: Literal["complete", "partial", "unreadable", "not_processed"] = "complete"
    confidence: float | None = Field(default=None, ge=0, le=1)
    width: int | None = None
    height: int | None = None
    lines: tuple[Line, ...] = Field(max_length=500)
    rotation: int = Field(default=0, ge=0, le=359)
    deskew: float = Field(default=0, ge=-7, le=7)
    language: str | None = None
    preprocessing: tuple[str, ...] = ()
    timings_ms: dict[str, float] = {}
    review_notes: tuple[str, ...] = ()
    alternate_lines: tuple[str, ...] = Field(default=(), max_length=24)
    confidence_source: Literal[
        "tesseract_word_score", "paddle_recognition_span_score", "unavailable"
    ] = "unavailable"
    coordinate_space: (
        Literal["original_image_pixels", "exif_normalized_pixels", "rendered_page_pixels"] | None
    ) = None


class Extraction(Contract):
    sha256: str
    pages: tuple[Page, ...] = Field(min_length=1, max_length=MAX_PAGES)

    @model_validator(mode="after")
    def bounds(self):
        if (
            len({p.number for p in self.pages}) != len(self.pages)
            or sum(len(line.text) for p in self.pages for line in p.lines) > MAX_TEXT_CHARS
        ):
            raise ValueError("Document extraction budget exceeded.")
        return self


class Located(Contract):
    text: str
    page: int
    line: int
    start: int
    end: int
    confidence: float | None = Field(default=None, ge=0, le=1)
    continuations: tuple["Located", ...] = Field(default_factory=tuple, max_length=3)


class Finding(Contract):
    test_name: Located
    value: Located | None = None
    unit: Located | None = None
    reference_range: Located | None = None
    report_flag: Located | None = None
    method: Located | None = None
    panel: Located | None = None
    comparison: Literal[
        "within_report_range",
        "below_report_range",
        "above_report_range",
        "outside_report_range",
        "not_compared",
    ] = "not_compared"
    uncertainty: tuple[str, ...] = ()
    confidence: float | None = Field(default=None, ge=0, le=1)


