# EzCare Simple verification

## Independent workspaces and care integration

The independent launcher ran with 141 verified asset files in Simple's own `data/assets` installation. Standalone Groq smoke checks blocked reads from Core, Gateway and Model after loading the test credential in memory. Repository status checks matched the pre-existing state of the three source repositories. The changes are uncommitted in Simple.

The bundle importer accepted a valid small transfer fixture and rejected altered contents. A fresh workstation needs an authorized asset export to reproduce the installed data. Installation and runtime were verified with the full local asset set.

| Area | Observed results |
| --- | --- |
| Backend and UI | Six API integration tests passed, covering guest reports, role onboarding, caregiver isolation, medical sharing scopes, consultation acceptance, slot conflicts, booking and rescheduling, cancellation, exact-revision draft review, acknowledgement, reminders, persistence, consent revocation and multi-page OCR. TypeScript and the Vite production build passed. |
| Browser | Edge verified both demo logins, patient measurement tracking, the shared doctor chart, creation of a private draft, a visibly fictional professional profile, upload and review, retrieved citations, cached discovery and mobile width. |
| Groq | Real GPT-OSS 20B direct chat and a contextual follow-up passed. Native hospital lookup returned live public map results. The native medical tool and direct local evidence mode each returned three source-bound citations. Delhi and Bengaluru each returned 12 live mapped entries with separately labeled cached institutional rows. |
| Local model | The one-command launcher independently started bundled CPU Ollama. MedGemma 2 answered a direct test prompt in 25.27 seconds including cold loading. The same local model selected chart entries for a private draft and selected three fixed intake preparation questions. |
| Restart and shutdown | The browser-created measurement, reviewed report and cited answer survived a real launcher restart. The doctor draft remained private. The default and browser-test databases returned `ok` on read-only integrity checks. Ctrl+C closed Vite, FastAPI and bundled Ollama. |
| Documents | A mixed six-page PDF preserved direct PDF text, scanned-page OCR, literal printed medication and date fields, and the original bytes. User edits stayed separate from the source transcription. |

## Engineering baseline comparison

The retrieval screen uses seven fixed topic cases and one unsupported case. Relevance is a title-based judgment over the approved evidence pool. The citation check verifies the displayed source and exact excerpt hash. This screen did not measure clinical relevance or whether an AI-generated medical claim is entailed by a source. Core E4 used a different private benchmark index and retained engineering timings with no independent clinical judgments. Its original report is retained in the installed asset bundle.

| Retrieval metric | Existing Simple | Independent Simple |
| --- | ---: | ---: |
| Precision@3 | 0.619 | 0.619 |
| Recall@3 | 0.175 | 0.175 |
| MRR@3 | 0.643 | 0.643 |
| nDCG@3 | 0.859 | 0.859 |
| Exact verified citations | 18/18 | 18/18 |
| Warm median request | 0.78 s | 0.32 s |
| First request | 7.63 s | 11.77 s |

| OCR across three printed fictional fixtures | Existing Tesseract | Updated automatic mode | Paddle-only |
| --- | ---: | ---: | ---: |
| Mean character error rate | 41.23% | 0.49% | 0% |
| Mean word error rate | 53.33% | 3.33% | 0% |
| Exact structured/numeric rows | 2/9 | 8/9 | 9/9 |
| Exact units | 3/9 | 9/9 | 9/9 |
| Median page time | 1.01 s | 11.68 s | 12.88 s |

These are small observations from this workstation. Automatic mode routed sparse, structured pages to PaddleOCR when the first pass did not yield usable table fields. It preserves differing transcriptions for review. [Per-case engineering results](docs/evaluation/engineering-comparison.json)

On five byte-identical English fixtures from Core, Simple matched Core's 12/12 numeric fields with both engines. The current medians on those five fixtures were 0.98 seconds with Tesseract and 11.80 seconds with PaddleOCR. [Core-fixture Tesseract results](docs/evaluation/core-fixtures-tesseract.json) · [Core-fixture PaddleOCR results](docs/evaluation/core-fixtures-paddle.json)

Current limitations include handwriting and broad language coverage, independent grounding and clinical validation, the manually reviewed credential workflow, and the private asset bundle required for a clean clone to reproduce offline evidence. Daily Groq use still needs a configured key. Notifications are in-app, while all appointment and care workflows remain fictional and local. [Roadmap](ROADMAP.md)

## Original Simple verification retained

| Area | Observed results |
| --- | --- |
| Python application | Three focused integration tests passed. They exercise registration, account and conversation isolation, cross-origin denial, consent revocation, an emergency interrupt, provider configuration errors, actual OCR, original file access, and exact RxNorm and LOINC lookup. |
| Browser | Microsoft Edge passed the landing page, both demo logins, the assistant’s expandable citation links, report upload and review, cached discovery, and a 390-pixel mobile layout without horizontal overflow. |
| Frontend and environment | TypeScript and the Vite production build passed. The launcher installed and then reused dependencies. Python dependency consistency passed. |
| Groq | Live GPT-OSS 20B completed a direct prompt and a fictional follow-up with the correct contextual name. A native hospital tool returned live mapped listings. A native medical knowledge tool returned three local citations after BGE-small retrieval and MiniLM reranking. The Groq key was present in the test process only. |
| Ollama | Local Ollama returned a real direct response from `medgemma2:e4b` on the retained CPU weights. MedGemma used direct chat mode. A separate Ollama model with native tool calling was not part of the check. |
| Public discovery | Direct live OpenStreetMap searches returned 12 map entries each in Delhi and Bengaluru. The final Delhi check returned 12 live hospital/clinic entries and 12 live doctor-practice entries. The government listing attempt used the verified four-entry institutional snapshot when the live request did not pass the public fetch checks. An explicitly offline search returned cached listings and verified destination directions. |
| Documents | The API extracted typed PDF text, ran Tesseract on a scanned PDF and a PNG report, and preserved the original numeric value after a separate correction. The assistant’s OCR tool ran on the signed-in patient’s document only. |
| Ingestion | A private synthetic fixture was encoded once in a disposable directory, retrieved with a valid source span, and skipped on a repeated ingest. The source archives were accessed in read-only mode. |
| Real restart and shutdown | A browser-created conversation retained its three citations across a complete launcher stop and restart. A browser-reviewed report and its original upload also remained available after signing back in. Ctrl+C completed FastAPI shutdown and both service ports closed. SQLite’s integrity check returned `ok`. |

### Historical scope notes

- Handwriting accuracy, representative clinical OCR, clinical correctness, and medical applicability remain unvalidated.
- PaddleOCR and automated NMC verification are deferred. The medication and terminology feature uses the existing exact-match subset. Doctor listings show publicly mapped practices with unverified credentials.
- The database has demonstrative follow-ups and appointments. Clinical care actions, booking, prescription release, publishing and model training are outside this local experiment.
- The application verifies and displays an educational subset. Other Core experiments and staging generations are outside its read surface.
- The Groq service needs a free-only configuration from the owner for everyday use. The live verification used the existing workstation credential without writing it into Simple.
