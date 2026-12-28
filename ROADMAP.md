# EzCare Simple roadmap

## Local PoC

- Run from Simple's own SQLite database and installed asset bundle. Transfer private bundles between authorized workstations without relying on Core, Gateway or Model during startup.
- Use temporary guest reports, consented patient and family profiles, and manually reviewed doctor profiles. Keep public map discovery in a separate read-only surface.
- Exercise patient-confirmed consultation requests, scoped sharing, in-app bookings, appointment changes, symptom intake, clinician draft review, acknowledgement, and personal and follow-up reminders.
- Repeat the V0.1 and V0.2 retrieval and printed-document comparisons with `scripts/evaluate_v02.py`. Keep engineering results and clinical evaluation requirements distinct.

## Remaining work

- Establish independent clinician-labeled relevance and grounding sets, multilingual report layout coverage and OCR calibration before considering any clinical use.
- Review additional clinical guidelines, textbooks, medicines and case studies source by source for local display rights. Evaluate broader contradictions and compare model grounding against human-assessed claims.
- Extend OCR beyond its evaluated English, printed-text scope. Improve rotated or low-quality pages with difficult layouts and keep a repeatable set of uncertain-field review cases.
- Add a documented consent and identity workflow for real caregiver relationships if a future project is governed for it. The present family permissions cover fictional local accounts.
- Verify source-specific redistribution rights before releasing public asset bundles. Publish no private corpus projections or MedGemma weights by default.
- Doctor review stays with the local operator. External appointments, automated registry checks, prescriptions, messaging delivery and clinical deployment are outside this PoC.
