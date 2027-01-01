# V0.5.1 document reliability

## Sterling sample investigation

The original Sterling Accuris sample was tested privately on Windows with Python 3.13.17 and the pinned pypdf 7.4.2. It was 6,908,257 bytes, unencrypted and 19 pages long. The application used disposable guest databases. The sample, candidate values, page text and any identifiers are excluded from Git and this report.

| Stage | Previous Gateway candidate | V0.5.1 hardening candidate |
| --- | --- | --- |
| Direct local worker | 2.008 s, 19 pages | 2.874 s, 19 pages |
| Bounded child worker | 3.167 s | 3.240 s |
| Medical Records upload | HTTP 201 in 4.289 s | HTTP 201 in 6.095 s, original bytes matched |
| Chat attachment | HTTP 200 in 3.188 s | HTTP 200 in 4.934 s, validated field card, zero failed attachments |
| Extraction status | 19 pages labeled complete | 19 pages labeled partial, usable text retained |
| Structured fields | Zero rows | 94 candidates on 18 pages, 49 with all four core fields |

These are single local measurements for each stage. The direct candidate process reached a 141.3 MiB peak working set including Python and the probe imports. No worker temporary entries remained after the candidate upload runs. Each recorded upload route succeeded on this sample. A representative upload success rate remains unknown.

The reported generic extraction error did not recur in the direct worker, the bounded upload worker, Medical Records or chat. Its precise exception, affected page and runtime conditions remain unknown. The reproducible downstream failure was zero structured results after successful extraction. The table recognizer missed `Biological Ref. Interval`, and dense rows with long labels could be assigned to a neighboring column. A separate rotated-text warning occurred on each page even though the page rotation flags were zero. The worker now marks such pages partial and retains the recoverable text. The added alias and improved column splitting address the verified downstream causes.

## Field verification

An independent local PDFium pass grouped glyphs by baseline and checked each candidate against a line with the same test name. It checked the literal recovered fields and skipped rotated glyphs. It took 1.067 s. This verifies agreement with another extraction engine. It cannot establish full clinical correctness, extraction recall or a false detection rate for this sample.

| Field | Candidate fields present | Matching on the same independent text line | Missing among 94 candidates |
| --- | ---: | ---: | ---: |
| Test name | 94 | 90 | 0 |
| Result | 67 | 63 | 27 |
| Unit | 58 | 54 | 36 |
| Reference interval | 86 | 73 | 8 |
| All four fields | 49 | 45 | 45 incomplete rows |

The four complete-looking rows without full agreement and the missing fields require human adjudication. The independent comparison can miss wrapped fields. Missing fields may also reflect a blank source cell or a continuation row. Nine representative fictional lab rows matched all 36 expected field slots, including two expected blanks. These cover CBC, lipids, thyroid, vitamin, liver and kidney panels, and a qualitative urine result. The fixture also checks selected method, flag, panel and source spans. It provides a reproducible engineering regression. It offers no estimate of accuracy on real reports.

## Processing and review

- The worker distinguishes selectable text, scanned pages and mixed reports. It keeps failed pages separate, retries supported encodings where bounded, and uses page-selective local OCR. A single open PDFium document can render eligible pages. Candidate text, alternative OCR and manual corrections retain distinct provenance.
- Limits remain 50 pages and 25 MiB per file, with 50 MiB across up to three chat attachments. The default PDF worker deadline is 150 seconds. OCR has a 92-second sub-budget by default. Two document workers are admitted at once by default. `.env.example` lists overrides and the source applies upper bounds. A busy worker request returns an actionable retry message. Cancellation releases its worker slot and avoids publishing the cancelled result.
- Strict parsing remains first. Narrow cross-reference and end-marker recovery reapplies the same active-content checks. Supported static forms have bounded literal extraction. The original stays available to authorized users as an attachment download.
- Table candidates retain available names, values, units, reference intervals, reported flags, methods, panels, dates and page spans. Missing fields stay blank. Chat and Medical Records separate literal fields, same-unit comparisons and arithmetic against an unambiguous printed interval from generated explanations. Printed flags and qualifiers are visible independently of arithmetic.
- Chat can show out-of-range arithmetic, explain a named parameter, compare the latest authorized reviewed reports, and identify items to discuss with a clinician. Local MedGemma receives the minimum authorized evidence through Gateway. Matching reviewed education appears with its citation if the model abstains. The application checks access again before releasing the explanation or reviewed reference. Clinical interpretation and treatment require a clinician.

The current pipeline streams bounded progress and preserves recovered pages. Interrupted work does not survive a process restart as an extraction job. The report comparison uses upload order and preserves printed dates separately in Medical Records. Rotated text within a selectable page, unusual encoding, dense wraps, photographs and novel laboratory layouts can still require manual review. Handwriting accuracy and representative English, Hindi and Tamil clinical-report coverage remain unvalidated.

Run the private probe from the application checkout. The output contains aggregated counts, timings and statuses only. Keep the sample and receipt outside Git.

```powershell
.\.venv\Scripts\python.exe -m scripts.verify_private_pdf --file '<authorized-local-PDF>' --output data/audit/sterling-summary.json
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider backend/tests/test_final_hardening.py
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --only ocr --output data/audit/frozen-ocr.json
```
