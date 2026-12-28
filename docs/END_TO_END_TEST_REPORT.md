# EzCare V0.3 end-to-end test report

The Windows workstation ran the V0.3 build from Simple with its own SQLite database and assets. The comparison baseline is Simple `4a7484d`. All users, credential files, clinical material and OCR inputs in the new journeys were fictional. Groq received public or fictional prompts with explicit sharing enabled. Evaluation measures software behavior and retrieval/OCR accuracy on these fixtures.

## Functional checks

| Check | Observed result |
| --- | --- |
| Backend | 22 tests passed, up from 18 at baseline. V0.3 checks include admin role and loopback restrictions, credential revisions and documents, suspension, token reuse, explicit guest transfer, pending-case access, case clarification, concurrent booking, local intake and handoff, scheduler idempotence, private drafts, exact-version review, closure, export, erase and backup/restore. Existing tests cover selected family profile access, revocation, patient isolation, provider failure and report upload limits. |
| Frontend | 5 tests passed. The Node suite exercises locale selection, translation catalogue entries, mocked API calls, multipart uploads, recovery feedback and safe citation links. The TypeScript check and Vite production build passed. |
| Launcher | `.\start.ps1 -NoBrowser` started Vite and FastAPI on the isolated loopback ports 5293 and 8893. Ctrl+C shut down Uvicorn cleanly. |
| Independent runtime | With file access to Core, Gateway and Model blocked in a verification process, Simple started, created a guest session and returned three hybrid-reranked citations. The access hook observed no calls to those repositories. |
| Existing database migration | A read-only source snapshot retained 4 accounts, 2 health profiles, 6 health records, 1 report and its original file, 2 professional profiles, 2 care associations and 1 reminder. Row counts matched before and after migration. SQLite integrity and foreign-key checks passed, and the original database file digest was unchanged. |
| Restart | An approved draft persisted across `start.ps1` restarts. An overdue fictional check-in inserted while the launcher was stopped changed to missed on startup and generated one notification. SQLite integrity and foreign-key checks passed. |
| Asset integrity | The installed bundle verified all 102 files. Asset activation and preparation receipts stayed unchanged. |
| Live Groq | `openai/gpt-oss-20b` returned a direct answer without a tool, named the fictional character in its follow-up, and selected the public hospital tool. The local evidence path and an explicit medical-knowledge request each returned three local citations. |
| Public discovery | Live OpenStreetMap returned twelve listings each for Delhi and Bengaluru along with four and three cached official-source entries, respectively. These responses provide no credential, availability or booking verification. |
| Model unavailable | The existing provider-unavailable test passed. An actual Ollama/MedGemma response was outside this run. |

## Edge journeys

The Windows Edge CDP smoke drove React controls and checked headings and horizontal overflow at 1365 and 390 pixels. The V0.3 and legacy navigation runs passed. The legacy run covered 32 guest, patient and doctor pages at both widths. The tests use the isolated database and save screenshots under the ignored `data/browser-checks` directory.

| Journey | What the browser exercised |
| --- | --- |
| Guest | Assistant evidence and linked sources, Hindi emergency response, temporary printed OCR review, dated measurement, explicit opt-in to register and transfer. |
| Patient | Registration, transferred original report and measurement, profile form, registered directory filter, consented consultation request, internal booking, reviewed draft acknowledgement and completion of the clinician-approved follow-up. |
| Doctor | Registration, two credential submissions, local approval, availability, consultation acceptance, scoped chart and imported measurement, private chart summary, revision to a scheduled follow-up and approval. |
| Administration | Login to a locally provisioned admin account, clarification and revision-bound review, account search, suspension/reactivation and operational activity. |
| AI boundaries | Evidence and emergency work in the browser. Fictional contextual follow-up and live Groq tool choice ran via the API. Adaptive answers, contradiction and consented clinician handoff ran in backend tests. |

Browser coverage samples complete pathways and responsive states. Detailed keyboard-only, assistive-technology and full-page Hindi usability validation remain open.

## Frozen retrieval comparison

The ten supported and two unsupported V0.2 cases use fixed topic labels and provenance checks. The engineering comparison preserves source query context and excludes private patient records.

| Metric | V0.2 | V0.3 |
| --- | ---: | ---: |
| Precision@3 | 0.4667 | 0.4667 |
| Topic Recall@3 | 0.80 | 0.80 |
| MRR@3 | 0.75 | 0.75 |
| Topic nDCG@3 | 0.7631 | 0.7631 |
| Citation integrity | 23/23 | 23/23 |
| Evidence with expected terms | 14 | 14 |
| Unsupported cases with returned evidence | 0/2 | 0/2 |
| Literal opposition control | Flagged | Flagged |
| First query | 11.9593 s | 6.7374 s |
| Warm median | 0.2342 s | 0.0849 s |

Timings compare separate runs on the workstation. Topic labels, expected terms and checked provenance are grounding proxies. The opposition result covers a controlled literal-negation case. [V0.2 historical results](evaluation/v02-comparison.json) · [V0.3 per-case results](evaluation/v03-engineering.json)

## Frozen printed OCR comparison

| Metric | V0.2 | V0.3 |
| --- | ---: | ---: |
| Exact structured rows | 24/30 | 27/30 |
| Exact numeric values | 28/30 | 29/30 |
| Exact units | 30/30 | 30/30 |
| Exact reference ranges | 24/30 | 27/30 |
| Exact printed medicine and strength | 1/1 | 1/1 |
| Blurred printed rows | 2/3 | 3/3 |
| Cursive-type printed rows | 1/3 | 3/3 |
| Scanned multi-page PDF | 6/9 | 6/9 |
| Mean character error rate | 0.49% | 0.12% |
| Mean word error rate | 3.33% | 0.83% |
| Median processing time | 14.80 s | 9.45 s |

The run processed all eight documents. It still produced three incorrect structured rows, all on the three-page PDF. The separate Hindi OCR fixture used Tesseract `eng+hin` and yielded 64 Devanagari characters. That fixture contains no numeric check. Printed cursive uses a font. Actual handwriting remains a manual review case, and no Hindi clinical extraction accuracy was measured.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider backend/tests
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m scripts.setup_assets --verify
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --only rag --output data/v03-rag-current.json
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --only ocr --output data/v03-ocr-current.json
.\.venv\Scripts\python.exe -m scripts.verify_live
```

For the V0.3 browser check, start an isolated `DATABASE_PATH` under `data`, provision a fictional admin there, and use the same database path with the launcher. Set `EZCARE_V03_BROWSER=1`, `EZCARE_SMOKE_OCR` to a fictional PNG and `EZCARE_V03_ADMIN` to the JSON object with the test account's email and password. Pass the actual `EZCARE_UI_PORT` if it differs from the default and run `node.exe scripts/browser-smoke.mjs`. Its activity and files stay in the isolated database and ignored browser directory.

Open functional and validation limits are mapped in the [product checklist](PRODUCT_COMPLETION_CHECKLIST.md) and [gap analysis](../GAP_ANALYSIS.md).
