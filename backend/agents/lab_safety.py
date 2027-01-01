"""Experimental critical-result review, independent from OCR and model explanation."""

from dataclasses import dataclass
from decimal import Decimal
from enum import IntEnum, StrEnum
import re

from ..services.documents.review import rows

VERSION = "p0-potassium-1"
EXPERIMENTAL = True
SOURCE = "https://guidelines.ukkidney.org/hyperkalaemia/10-1-i-hyperkalaemia-in-the-community-guidelines-1-1-12-1/10-1-4-i-hyperkalaemia-in-the-community-guidelines-4-1-4-2/"
_POTASSIUM = re.compile(r"(?:(?:serum|plasma) )?(?:potassium|k\+)(?:[, ]+(?:serum|plasma))?\Z", re.I)
_NUMBER = re.compile(r"\d{1,3}(?:\.\d{1,3})?\Z")
_QUALIFIER = re.compile(r"hemoly[sz]|haemoly[sz]|clot|invalid|contaminat|repeat specimen", re.I)
_FLAG = re.compile(r"\b(?:critical|panic|urgent|alert)\b", re.I)


class SourceState(StrEnum):
    ATTESTED = "transcription_attested"
    PRINTED = "printed_unconfirmed"
    OCR_UNCERTAIN = "uncertain_ocr"
    INCOMPLETE = "incomplete_or_qualified"


class Level(IntEnum):
    NONE = 0
    VERIFY = 1
    PROMPT_REVIEW = 2
    URGENT_ASSESSMENT = 3


@dataclass(frozen=True)
class Finding:
    analyte: str
    value: str
    unit: str
    interval: str
    flag: str
    page: int | None
    extraction: str
    source_state: SourceState
    level: Level


def assess_report(report):
    pages = {item["number"]: item for item in report.get("pages", [])}
    evaluated = list(rows(report))
    alerts = []
    for row in evaluated:
        label, value, unit, flag = (row[key] for key in ("test_name", "value", "unit", "report_flag"))
        if not _POTASSIUM.fullmatch(" ".join(label.split())) and not _FLAG.search(flag):
            continue
        page = pages.get(row["page"], {})
        method = page.get("method", "")
        attested = bool(report.get("saved") or report.get("reviewed"))
        number = Decimal(value.strip()) if _NUMBER.fullmatch(value.strip()) else None
        comparable = number is not None and re.fullmatch(r"mmol\s*/\s*l", unit.strip(), re.I)
        contradicting = len({(entry["value"], entry["unit"]) for entry in evaluated
                             if _POTASSIUM.fullmatch(entry["test_name"].strip())}) > 1
        has_qualification = _QUALIFIER.search(" ".join(
            [flag, row["method"] or "", *(line["text"] for line in page.get("lines", []))]))
        if not comparable or contradicting or has_qualification or page.get("status") != "complete":
            state = SourceState.INCOMPLETE
        elif attested:
            state = SourceState.ATTESTED
        elif method in {"embedded_pdf_text", "plain_text"}:
            state = SourceState.PRINTED
        else:
            state = SourceState.OCR_UNCERTAIN
        potassium = bool(_POTASSIUM.fullmatch(" ".join(label.split())))
        if _FLAG.search(flag):
            level = Level.PROMPT_REVIEW
        elif not potassium:
            continue
        elif state == SourceState.INCOMPLETE and (number is None or not comparable or number >= Decimal("6.0")):
            level = Level.VERIFY
        elif not comparable or number < Decimal("6.0"):
            continue
        elif state == SourceState.ATTESTED and number >= Decimal("6.5"):
            level = Level.URGENT_ASSESSMENT
        else:
            level = Level.PROMPT_REVIEW
        alerts.append(Finding(label, value, unit, row["reference_range"], flag, row["page"],
                              method, state, level))
    return tuple(alerts)


def guidance(findings):
    if not findings:
        return ""
    level = max(finding.level for finding in findings)
    if level == Level.URGENT_ASSESSMENT:
        return ("The confirmed transcription includes a potentially critical result. "
                "Seek urgent in-person assessment now and show the original report.")
    if level == Level.PROMPT_REVIEW:
        return ("This report contains a potentially significant result. Contact the ordering clinician or lab promptly today "
                "and confirm it against the original report. If the person is acutely unwell, seek emergency help now.")
    return ("The value or its source is uncertain. Contact the ordering clinician or lab promptly to confirm the original "
            "result, units and any qualifiers before relying on the transcription.")
