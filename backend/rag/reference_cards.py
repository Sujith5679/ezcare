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


# Original educational summaries. Scope is explicit for references limited to adults.
CLINICAL_CARDS = (
    (r"\b(?:urinary tract infection|uti|bladder infection|cystitis)\b", "Bladder infection (UTI) in adults",
     NIDDK + "/health-information/urologic-diseases/bladder-infection-uti-in-adults/symptoms-causes",
     "NIH NIDDK", "2024-04", "adult",
     "A bladder infection (cystitis), a type of urinary tract infection (UTI), can cause burning with urination and a frequent urge to urinate. "
     "Some people also notice lower abdominal discomfort or blood in the urine."),
    (r"\b(?:gastroesophageal reflux(?: disease)?|acid reflux|gerd)\b", "Symptoms and causes of GER and GERD in adults",
     NIDDK + "/health-information/digestive-diseases/acid-reflux-ger-gerd-adults/symptoms-causes",
     "NIH NIDDK", None, "adult",
     "Acid reflux, also called gastroesophageal reflux, can cause heartburn and the return of stomach contents into the throat or mouth. "
     "People with gastroesophageal reflux disease (GERD) can also have trouble swallowing, a chronic cough or hoarseness."),
    (r"\ban[ae]mia\b", "Symptoms of anemia", "https://www.nhlbi.nih.gov/health/anemia/symptoms",
     "NIH NHLBI", None, "general",
     "Anemia can cause tiredness or weakness, shortness of breath, dizziness or headaches. "
     "People with mild anemia may have no symptoms."),
    (r"\b(?:sinusitis|sinus infection)\b", "Sinusitis", "https://medlineplus.gov/ency/article/000647.htm",
     "MedlinePlus Medical Encyclopedia", None, "general",
     "Sinusitis (a sinus infection) can cause nasal congestion, facial pressure, or pain around the face and eyes."),
)


def clinical_references(topic):
    return [dict(title=title, url=url, locator="Symptoms", license="original_summary", license_url=url,
                 document=url, revised_on=revised, publisher=publisher, kind="Government health education",
                 version="1", generation="clinical-reference-cards-v1", population=population,
                 sha256=digest(text.encode()), excerpt=text, attribution=f"EzCare summary of {publisher} material")
            for pattern, title, url, publisher, revised, population, text in CLINICAL_CARDS if re.search(pattern, topic, re.I)]
