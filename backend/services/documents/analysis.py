"""Conservative source-text extraction and arithmetic against the report's own ranges."""

import re
from decimal import Decimal, InvalidOperation

from .contracts import Finding, Located

NUMBER = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
PART = re.compile(r"(?:^|;)\s*(Test|Value|Unit|Range|Flag)\s*:\s*([^;]*)", re.I)


def locate(page, line, text, start=0, end=None):
    end = len(text) if end is None else end
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return (
        Located(text=text[start:end], page=page, line=line, start=start, end=end)
        if start < end
        else None
    )


def compare(value, unit, interval, *, ocr=False, qualified=False):
    if ocr:
        return (
            "not_compared",
            "OCR transcription requires source confirmation; confidence is not calibrated clinical correctness.",
        )
    if qualified:
        return (
            "not_compared",
            "Range applicability has population/conditional qualifications; no patient assumptions were made.",
        )
    if not value or not unit or not interval:
        return "not_compared", "Value, unit or report-provided reference range is missing."
    if not re.fullmatch(NUMBER, value):
        return "not_compared", "Value is unreadable, ambiguous, censored or not a single number."
    if unit.strip().casefold() in {"?", "unknown", "unreadable", "n/a"}:
        return "not_compared", "Unit is unreadable or ambiguous."
    bounds = interval.strip()
    if bounds.endswith(" " + unit):
        bounds = bounds[: -(len(unit) + 1)].rstrip()
    match = re.fullmatch(rf"({NUMBER})\s*[-–]\s*({NUMBER})", bounds)
    try:
        number = Decimal(value)
    except InvalidOperation:
        return "not_compared", "Invalid number."
    if match:
        lower, upper = map(Decimal, match.groups())
        if lower > upper:
            return "not_compared", "Reference range is reversed or ambiguous."
        return (
            "below_report_range"
            if number < lower
            else "above_report_range"
            if number > upper
            else "within_report_range"
        ), ""
    match = re.fullmatch(rf"(<=|>=|<|>|≤|≥)\s*({NUMBER})", bounds)
    if match:
        operator, raw = match.groups()
        limit = Decimal(raw)
        valid = {
            "<": number < limit,
            ">": number > limit,
            "<=": number <= limit,
            ">=": number >= limit,
            "≤": number <= limit,
            "≥": number >= limit,
        }[operator]
        return ("within_report_range" if valid else "outside_report_range"), ""
    return (
        "not_compared",
        "Range notation or range units are ambiguous; no unit conversion or outside range was invented.",
    )


ALIASES = {
    "test": "test", "test name": "test", "analyte": "test", "parameter": "test", "investigation": "test",
    "result": "value", "results": "value", "observed value": "value", "test result": "value", "value": "value",
    "unit": "unit", "units": "unit", "uom": "unit",
    "range": "range", "reference range": "range", "reference interval": "range",
    "biological reference interval": "range", "biological ref interval": "range",
    "biological ref range": "range", "normal range": "range", "normal interval": "range",
    "ref interval": "range", "ref range": "range", "reference limits": "range",
    "flag": "flag", "status flag": "flag", "abnormal flag": "flag", "h l": "flag",
    "method": "method", "assay method": "method", "methodology": "method",
    "जांच": "test", "जाँच": "test", "परीक्षण": "test", "परिणाम": "value", "इकाई": "unit", "संदर्भ सीमा": "range",
    "பரிசோதனை": "test", "முடிவு": "value", "அலகு": "unit",
    "குறிப்பு வரம்பு": "range", "குறிப்பு வரம்புகள்": "range",
}
COLUMN = re.compile(r"\S.*?(?=\s{2,}|$)")
RESULT = re.compile(
    rf"(?:[<>]=?|[≤≥])?\s*{NUMBER}|(?:non[ -]?)?reactive|negative|positive|not detected|detected|"
    r"absent|present|trace|normal|within limits|borderline|equivocal|indeterminate|"
    r"pending|not performed|not available|n/?a|[-–—]+", re.I,
)
STOP = re.compile(
    r"^(?:interpretation|comments?|notes?|disclaimer|remarks?|clinical significance|"
    r"specimen details|patient details|end of report|references?)\s*(?::|$)", re.I,
)
PANEL = re.compile(
    r"\b(?:panel|profile|haematology|hematology|biochemistry|complete blood count|"
    r"clinical pathology|immunology|serology|urinalysis|kidney function|liver function)\b", re.I,
)
METHOD = re.compile(r"^\s*(?:test\s+)?(?:method|methodology|technique)\s*:\s*(\S.+)$", re.I)
DATE = re.compile(
    r"\b(?:date|collect(?:ed|ion)|report(?:ed|ing)|received|released|verified)\b"
    r"[^;\n]{0,24}?\b(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|"
    r"\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2}[- ](?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
    r"[a-z]*[- ]\d{2,4})\b", re.I,
)
QUALIFIED = re.compile(r"\b(?:female|male|children|pregnan\w*|pediatric|paediatric|age|fasting|nonfasting|adult)\b", re.I)


def columns(text):
    if "|" not in text:
        return [match.span() for match in COLUMN.finditer(text)]
    dividers = [match.start() for match in re.finditer(r"\|", text)]
    spans = list(zip([-1, *dividers], [*dividers, len(text)], strict=True))
    if text.lstrip().startswith("|"):
        spans = spans[1:]
    if text.rstrip().endswith("|"):
        spans = spans[:-1]
    return [(left + 1, right) for left, right in spans]


def column_name(text):
    normalized = " ".join(re.sub(r"[./()-]", " ", text.casefold()).split())
    return ALIASES.get(normalized)


def anchor(line, start, end):
    word = next((word for word in line.words if word.start is not None and start <= word.start < end), None)
    if word and word.layout_x is not None:
        return word.layout_x
    if word and word.bbox:
        return word.bbox[0]
    return start


def read_columns(page, index, line, spans, names, anchors):
    if "|" in line.text:
        if len(spans) != len(names):
            return {}
        return {name: locate(page, index, line.text, *span) for name, span in zip(names, spans, strict=True)}
    values = {}
    for start, end in spans:
        position = anchor(line, start, end)
        nearest = min(range(len(anchors)), key=lambda i: abs(anchors[i] - position))
        key = names[nearest]
        candidate = line.text[start:end].strip()
        # A split label can extend toward the result column. Merge only the preceding
        # non-numeric fragment, while keeping its exact source span.
        if (key == "value" and "test" in values and "value" not in values and not RESULT.fullmatch(candidate)
                and anchors[names.index("test")] < position < anchors[nearest]):
            test = values["test"]
            values["test"] = locate(page, index, line.text, test.start, end)
            continue
        if key in values:
            if key == "test" and values[key]:
                values[key] = locate(page, index, line.text, values[key].start, end)
                continue
            if key == "range" and values[key]:
                values[key] = locate(page, index, line.text, values[key].start, end)
                continue
            # Two candidates for a result, unit, flag or method make the alignment ambiguous.
            return {}
        values[key] = locate(page, index, line.text, start, end)
    return values


def literal_with_score(line, value):
    if value is None:
        return None
    scores = [word.confidence for word in line.words
              if word.start is not None and word.end is not None
              and word.start < value.end and word.end > value.start]
    return value.model_copy(update={"confidence": min(scores) if scores and None not in scores else None})


def displayed(value):
    if not value:
        return None
    if isinstance(value, dict):
        return "\n".join([value["text"], *(item["text"] for item in value.get("continuations", []))])
    return "\n".join([value.text, *(item.text for item in value.continuations)])


def extend_literal(value, continuation):
    if value is None:
        return continuation
    return value.model_copy(update={"continuations": (*value.continuations, continuation)[:3]})


def fields(extraction):
    findings, headings, dates, qualifications = [], [], [], []
    for page in extraction.pages:
        start_page = len(findings)
        names, anchors, panel, pending_name = None, None, None, None
        ocr = page.method in {"windows_ocr", "tesseract_ocr", "paddle_ocr"}
        for index, line in enumerate(page.lines):
            text = line.text
            full = locate(page.number, index, text)
            if not full:
                continue
            stripped = full.text
            if DATE.search(text) and not re.search(r"\b(?:dob|d\.o\.b|birth)\b", text, re.I):
                dates.append(full)
            if qualification := METHOD.match(text):
                qualifications.append(full)
                if len(findings) > start_page and findings[-1][0].test_name.line + 2 >= index:
                    method = locate(page.number, index, text, *qualification.span(1))
                    findings[-1] = (findings[-1][0].model_copy(update={"method": literal_with_score(line, method)}),
                                    *findings[-1][1:])
                continue
            if STOP.match(stripped):
                names, anchors, pending_name = None, None, None
                qualifications.append(full)
                continue
            parts = list(PART.finditer(text))
            values = {match[1].casefold(): locate(page.number, index, text, *match.span(2)) for match in parts}
            if parts and len(values) != len(parts):
                pending_name = None
                continue
            if not parts:
                spans = columns(text)
                labels = [column_name(text[start:end].strip()) for start, end in spans]
                if {"test", "value"}.issubset(labels) and all(labels) and len(set(labels)) == len(labels):
                    names, anchors = labels, [anchor(line, start, end) for start, end in spans]
                    pending_name = None
                    continue
                if len(spans) == 1 and PANEL.search(stripped) and len(stripped) <= 100:
                    panel = full
                    headings.append(full)
                    pending_name = None
                    continue
                if names:
                    values = read_columns(page.number, index, line, spans, names, anchors)
                if (names and len(findings) > start_page and not values.get("test") and not values.get("value")
                        and values.get("range") and findings[-1][0].test_name.line + 3 >= index
                        and (QUALIFIED.search(values["range"].text) or findings[-1][0].reference_range is None)):
                    last = findings[-1][0]
                    range_ = extend_literal(last.reference_range, literal_with_score(line, values["range"]))
                    findings[-1] = (last.model_copy(update={"reference_range": range_}), *findings[-1][1:])
                    qualifications.append(full)
                    continue
            name, value = values.get("test"), values.get("value")
            valid_name = name and len(name.text) <= 150 and any(char.isalpha() for char in name.text)
            if valid_name and not value and not values.get("unit") and not values.get("range"):
                pending_name = name if names and not parts and len(columns(text)) == 1 else None
                continue
            if value and not valid_name and pending_name and pending_name.line + 1 == index:
                name, valid_name = pending_name, True
            elif valid_name and value and pending_name and pending_name.line + 1 == index and name.text[:1].islower():
                name = extend_literal(pending_name, name)
            pending_name = None
            if not valid_name or (not parts and value and not RESULT.fullmatch(value.text)):
                continue
            if not value and not (values.get("unit") or values.get("range")):
                continue
            if not parts and (DATE.search(name.text) or re.search(
                    r"\b(?:patient|registration|barcode|sample id|report id|age\s*:|gender\s*:)\b", name.text, re.I)):
                continue
            parsed = {key: literal_with_score(line, item) for key, item in values.items()}
            name = name if name.line != index else literal_with_score(line, name)
            scores = [item.confidence for item in parsed.values() if item]
            findings.append((Finding(
                test_name=name, value=parsed.get("value"), unit=parsed.get("unit"),
                reference_range=parsed.get("range"), report_flag=parsed.get("flag"),
                method=parsed.get("method"), panel=panel,
                confidence=min(scores) if scores and None not in scores else None,
            ), ocr, page.status != "complete"))
    result = []
    for finding, ocr, partial in findings:
        literal_range = displayed(finding.reference_range)
        comparison, reason = compare(
            displayed(finding.value), displayed(finding.unit), literal_range, ocr=ocr,
            qualified=bool(literal_range and QUALIFIED.search(literal_range)),
        )
        uncertainty = (reason,) if reason else ()
        if partial:
            comparison = "not_compared"
            uncertainty += ("The page extraction is partial. Check the printed source before comparing this result.",)
        if ocr and finding.confidence is not None and finding.confidence < 0.8:
            uncertainty += ("Low OCR engine score in a report field; explicit source review/correction is required.",)
        flag = finding.report_flag.text.upper() if finding.report_flag else ""
        if comparison == "within_report_range" and flag in {"H", "L", "HIGH", "LOW"}:
            uncertainty += ("Report-provided flag differs from the arithmetic comparison; preserve both and confirm with the source.",)
        result.append(finding.model_copy(update={"comparison": comparison, "uncertainty": uncertainty}))
    return tuple(result), tuple(headings), tuple(dates), tuple(qualifications)

