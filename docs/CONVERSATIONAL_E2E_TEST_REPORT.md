# Conversational verification

## V0.4.1 Track B

The baseline was Simple commit `98d1543`. The current suite passed 38 backend checks, six frontend checks and the TypeScript/Vite production build. The connected Edge walkthrough used an isolated SQLite database with the two fictional Track B accounts. It covered Tamil emergency guidance, a patient chat booking and confirmation, the corresponding doctor schedule, the authorized report and original download in chat, and the clinical draft page at desktop and mobile widths.

| Check | Observation |
| --- | --- |
| Phone-photo uploads | A fictional 3024 × 4032 PNG returned a generic extraction error as `image/png` and a 415 under the generic MIME type at baseline. The current chat accepted the original bytes under `application/octet-stream` and extracted both expected laboratory values after validating image dimensions. |
| Intent recognition | The nine fixed prompts scored 5/9 on deterministic routing, 8/9 on the first hybrid pass and 9/9 on the final hybrid pass. The final planner calls took 9.2–20.2 s. |
| OCR | Exact printed rows improved from 28/30 to 29/30. The frozen three-page scan improved from 7/9 to 8/9. Numeric values and units were exact on 30/30 rows. The remaining row had an unreadable reference interval. Median fixture time was 10.77 s, down from 12.49 s. |
| Retrieval | Precision@3 was 0.4667, recall@3 0.80, MRR 0.75 and nDCG@3 0.7631. All 23 citations passed integrity checks and the unsupported test queries returned no evidence. In this run, median warm retrieval was 0.086 s and the cold query took 7.36 s. |
| General routing | The configured Groq service rejected access to its model. The restarted application returned a newly generated Ollama response with the local fallback label in 15.1 s. |
| Medical routing | The installed `medgemma2:e4b` generated a cited educational answer in 8.0 s and explained the fictional doctor's scoped report in 29.9 s. One private blood-pressure probe returned the existing sourced guidance when local generation did not produce an accepted explanation. |
| Emergency and authorization | The Tamil chest-pain and breathing-difficulty paraphrase returned the emergency response in 0.04 s without inference. The fictional high-glucose and HbA1c probe received immediate sourced guidance in 0.01 s without inference. Regression checks verify emergency interruption, session and profile isolation, revoked report sharing during generation and at-most-once booking confirmation. [India emergency helpline](https://www.india.gov.in/directory/helpline?_rsc=1k35s) |
| Public discovery | Read-only OpenStreetMap returned 12 mapped results each in Chennai and Delhi. Institutional results were labelled as cached. |

The [intent evaluation](INTENT_ROUTING_EVALUATION.md), [model comparison](MODEL_COMPARISON.md), [integration review](API_MCP_INTEGRATIONS.md) and [Track B report](TRACK_B_COMPLETION_REPORT.md) document the fixtures and remaining limitations.

To repeat the Track B browser test, provision the two accounts against a fresh isolated SQLite database, start that instance, and run `node.exe scripts/browser-smoke.mjs` with `EZCARE_TRACK_B_BROWSER=1` and its `EZCARE_UI_PORT`. The script confirms a booking, so use a fresh fixture database for each full run. Captures are written to the ignored `data/browser-checks` folder.

## Historical V0.4 verification

Baseline is Simple commit `9361001` plus the subsequently committed Core retirement work. Tests used fictional records and ignored SQLite databases. No new datasets or model weights were installed.

## Chat and portal refinement

The revised Edge journey on ports 5184 and 8784 checked Enter and Shift+Enter, multiple attachment previews, removal before sending, stopped processing and retry, and extraction of two PNGs in one chat turn. It verified the chat’s symptom follow-up, doctor overview, patient timeline and shared report views, an appointment created in chat appearing in the patient overview, and a clinician-approved follow-up appearing in Care plans. Both desktop and mobile checks passed. The V0.3 four-role journey also passed with a natural-language evidence prompt.

All 29 backend tests passed, including idempotent attachment retries, cross-session isolation, invalidation of old forms when switching family profiles, a protected follow-up to a private report, and printed prescription extraction with review. An embedded-text PDF yielded the exact printed medicine name and strength from the fictional fixture. All five frontend checks and the production build passed.

The configured Groq model answered a fictional general question after consent. In the same conversation, Ollama's `medgemma2:e4b` selected a verified local excerpt for a public HbA1c question in 10.8 seconds. Groq then answered a follow-up about the fictional character using the earlier general context. The local education turn stays outside the online history. Local inference timing varies, and the assistant uses the verified excerpts directly when local ranking times out or returns an invalid selection.

These are software and transcript checks with fictional fixtures. Handwriting and clinical accuracy remain unvalidated.

## Observed workflows

| Check | Result |
| --- | --- |
| Standalone Windows startup | `start.ps1 -NoBrowser` served the isolated frontend and API on ports 5294 and 8894. |
| Four-role Edge journey | Guest chat recorded a measurement, read it in Tracking, uploaded a report inside chat and got deterministic emergency guidance. Doctor chat published a slot and revised the care record through a private follow-up draft. Patient chat booked, set a reminder and confirmed the booking in Appointments, then read the approved follow-up in Care plans. Operator chat displayed live system and application status. Desktop and mobile screenshots passed overflow and heading checks. |
| V0.3 browser regression | Passed guest transfer and onboarding, Hindi emergency reply, administrator credential clarification and approval, clinician draft revision, internal booking and follow-up completion. |
| Backend conversation checks | 27 tests passed, including 22 V0.3 regressions. They cover concurrent confirmation and idempotent retry, cancelling a staged reminder, revoked consent, outsider session isolation, chart and dashboard synchronization, guest uploads, manual transcription, paired blood pressure, appointment booking, intake questions, exact approvals and scheduling. |
| Frontend | The five V0.3 unit and integration checks and the TypeScript/Vite production build passed. The Edge suite exercises the new form, table, action and confirmation renderer. |
| Live Groq | The configured `openai/gpt-oss-20b` returned general chat without a tool, preserved the fictional character in follow-up and selected `hospital_search` in a separate native-tool smoke. The deterministic public directory also returned sourced results. The explicit evidence request and local evidence lookup each returned three citations. |
| Optional Ollama | The configured loopback listener was unavailable. The provider contract checks verify that private calls target the Ollama URL, omit the Groq header, run without native tools, and surface an operator outage. Live MedGemma inference and clinical-quality comparison remain open. |
| Persistent scheduling | Pending confirmations expire and bind to the conversation revision. Repeated scheduler runs create one latest missed recurrence. Existing booking overlap, scoped monitoring, session-revocation and SQLite backup tests remain in the suite. |

## Fixed engineering cases

| Measure | V0.3 | V0.4 |
| --- | ---: | ---: |
| Retrieval Precision@3 | 0.4667 | 0.4667 |
| Topic Recall@3 | 0.80 | 0.80 |
| MRR@3 | 0.75 | 0.75 |
| Topic nDCG@3 | 0.7631 | 0.7631 |
| Citation integrity | 23/23 | 23/23 |
| Unsupported evidence returned | 0/2 | 0/2 |
| First query | 6.74 s | 6.42 s |
| Warm median | 0.085 s | 0.100 s |
| Three-page scanned PDF exact rows | 6/9 | 7/9 |
| Three-page scanned PDF exact values | 8/9 | 8/9 |
| Full printed OCR suite exact rows | 27/30 | 28/30 |
| Full printed OCR suite median | 9.45 s | 10.13 s |

The frozen OCR run still contains two inaccurate rows. Printed-fixture evaluation and label/term checks are engineering evidence, with independent handwriting, broad clinical contradiction evaluation and claim entailment still open. Extractive statements shown in chat retain literal citations. [V0.4 results](evaluation/v04-conversation-engineering.json) · [V0.3 results](evaluation/v03-engineering.json)

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider backend/tests
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m scripts.verify_live
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --only rag --output data/v04-rag.json
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --only ocr --case scanned_pdf --output data/v04-ocr-scanned.json
```

For the browser run, start an isolated database, provision a fictional administrator, and pass its private JSON credentials using `EZCARE_V03_ADMIN`. Set `EZCARE_V04_BROWSER=1`, `EZCARE_SMOKE_OCR` to a fictional PNG and `EZCARE_UI_PORT` to the test port before running `node.exe scripts/browser-smoke.mjs`. Use a fresh database when repeating the full booking and approval flow. Keep screenshots and private test credentials under the ignored data directory.

Detailed coverage and gaps are in the [tool matrix](TOOL_REGISTRY.md) and [gap analysis](../GAP_ANALYSIS.md).
