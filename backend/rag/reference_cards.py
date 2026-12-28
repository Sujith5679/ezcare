"""Reviewed local educational summaries with citations to their primary sources."""

import re

from ..sources import digest

NIDDK = "https://www.niddk.nih.gov"
CARDS = (
    (
        r"\b(?:a1c|hba1c|hemoglobin a1c)\b",
        "The A1C Test & Diabetes", "/health-information/diagnostic-tests/a1c-test",
        "What is the A1C test?", "2018-04",
        "Hemoglobin A1C (HbA1c) is a blood test that estimates average glucose over roughly three months. "
        "The result is expressed as a percentage. It gives a longer-term view than a single glucose measurement.",
    ),
    (
        r"\b(?:egfr|gfr|glomerular filtration rate|uacr|urine albumin)\b",
        "Chronic Kidney Disease Tests & Diagnosis", "/health-information/kidney-disease/chronic-kidney-disease-ckd/tests-diagnosis",
        "Blood test for GFR and urine test for albumin", "2016-10",
        "Estimated glomerular filtration rate (eGFR) describes how well the kidneys filter blood. "
        "A urine albumin-to-creatinine ratio (UACR) checks for albumin in urine relative to creatinine. "
        "These tests describe different aspects of kidney health. A clinician interprets results in context.",
    ),
)


def references(question):
    matches = []
    for alias, title, path, section, revised, text in CARDS:
        if re.search(alias, question, re.I):
            matches.append(dict(title=title, url=NIDDK + path, locator=section, license="original_summary",
                                license_url=NIDDK + "/copyright", document=path, revised_on=revised,
                                publisher="NIH NIDDK", kind="Government health education", version="1",
                                generation="reviewed-reference-cards-v1", sha256=digest(text.encode()), excerpt=text,
                                attribution="EzCare summary of NIH NIDDK educational material"))
    return matches
