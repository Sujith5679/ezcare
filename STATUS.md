# EzCare Simple verification

## V0.6.4 P3 research freeze candidate

P3 separates a proposed or existing medication from a reported dose, checks question meaning and times the local inference stages. Verification passed 147 backend tests, 8 frontend tests, 122 Gateway tests, the production build, 13 integration and boundary checks, and three Edge journeys. The small paired run reduced median prompt tokens and warm reply time while losing two qualified explanations on the evidence probe. The candidate is for owner review with open dependency advisories and independent clinical validation. P4, the reserved evaluation and Track A remain paused. [Implementation and limitations](docs/v0.6/P3_INTEGRATION_AND_HARDENING.md) · [Results and reproduction](evaluations/v0.6/p3-integration/README.md)

## V0.6.3 P2.1 candidate for owner review

P2.1 compared native MedGemma, structured Gateway and the complete app on four paired fictional cases. The guarded arms recovered four sourced replies each from a baseline of zero with the same model. The full replay completed all 75 consultations and 151 turns, with 10/10 model-free emergency escalations, 67/189 question dimensions and one of 39 qualified differentials. Repetition, evidence grounding and latency remain limitations. All 137 backend tests, 122 Gateway tests, eight frontend tests, the production build and five Edge turns passed. The frozen timings include a documented 70-second evaluation profile after runtime timeouts. The results point to prompting, state, evidence verification and model variability. Track A and P3 remain paused for owner review. [Diagnostics](docs/v0.6/P2_1_REASONING_DIAGNOSTICS.md) · [Evaluation and reproduction](evaluations/v0.6/p2.1-diagnostics/README.md)

## V0.6.2 P2 candidate for owner review

P2 adds consent-checked chart follow-up, more careful reconciliation of short answers, applicable source checks, report provenance and bounded CPU admission. The live frozen replay completed 75 consultations and 151 turns. It escalated 10/10 emergency openings without a model call, preserved the potassium result and issued no opening scope redirects. The P1 to P2 question-dimension screen fell from 64/189 to 56/189, and the differential screen fell from 1/39 to 0/39. The adaptive run found a qualified, cited possibility in one of eight fictional cases and followed seven of ten distinct patient-response branches. Median reply time was 13.88 seconds and p95 was 20.21 seconds. Application tests passed 131/131, Gateway passed 122/122, and all eight frontend tests, the production build and five visible Edge turns passed. Independent clinician review and any use of the reserved set await owner approval. [Implementation](docs/v0.6/P2_CLINICAL_REASONING_AND_EVIDENCE.md) · [Measured results](evaluations/v0.6/p2-reasoning/README.md)

## V0.6.1 P1 candidate for owner review

The on-device semantic path completed a serial replay of 75 published consultations and 151 patient turns. It escalated 10/10 emergency openings without an Ollama attempt, preserved the frozen potassium safety result, and issued 0/75 opening scope redirects. The question-dimension screen improved from 15/189 to 64/189 across all turns, with a qualified differential term in 1/39 eligible cases. The replay made 133 private local attempts, with 129 Gateway accepts and no cloud requests. The median reply time was 13.74 seconds. Memory follow-up, short-answer capture, equivalent-question suppression and scope classification still have observed gaps. Verification passed 123 application tests, 122 Gateway tests, eight frontend tests and the production build. Independent clinical review and the final evaluation await owner approval. [P1 implementation](docs/v0.6/P1_CONVERSATIONAL_INTELLIGENCE.md) · [Measured results and reproduction](evaluations/v0.6/p1-conversation/README.md)

## V0.6.0 P0 candidate for owner review

The fictional P0 replay displayed immediate escalation for all ten frozen emergency openings with Ollama unreachable. The revised Gateway hook released 22 of 24 archived candidates and continued to block two containing unsupported reassurance. The frozen potassium report retained its literal fields and gained prompt review guidance. Verification passed 114 application tests, 122 Gateway tests, eight frontend tests, the production build and two Edge journeys with five visible turns. The 50 reserved cases are private and unevaluated. Clinical thresholds and release criteria await independent review. [Implementation](docs/v0.6/P0_SAFETY_AND_PRIVACY.md) · [Evaluation and reproduction](evaluations/v0.6/p0-safety/README.md)

## V0.5.1 hardening candidate for owner review

The candidate preserves the standalone app and bundles Gateway `0.2.0rc2`. Final local verification passed 70 backend tests, 122 Gateway tests, eight frontend tests, the production build, and the four-role Edge journey. Frozen scores held at 34/34 intents, 30/30 serial printed OCR rows, 0.5667 precision@3, 0.80 recall@3 and 22/22 citation integrity. Live synthetic Groq and Ollama probes, browser privacy, restart persistence and isolated backup restore passed. The Sterling sample returned structured candidates on 18 of 19 partial pages. Independent PDFium text agreed on all four core fields for 45 of 49 complete-looking rows. The earlier generic upload failure did not recur. Clinical accuracy and production security remain open. [Release verification](docs/V051_RELEASE_READINESS.md) · [Sterling investigation](docs/V051_DOCUMENT_RELIABILITY.md) · [Privacy and threat model](docs/PRIVACY_AND_THREAT_MODEL.md)

## Gateway integration candidate

The standalone app installs the existing Gateway as an in-process package. All LLM calls use its task router and validated provider adapters. Live Groq conversation and tool chaining, local MedGemma, the standalone Edge journey and existing application regressions passed. The comparison leaves the frozen release and Track A pause intact. [Verification, latency and configuration](docs/GATEWAY_INTEGRATION.md)

## V0.5.1 candidate for owner review

The candidate adds consented profile answers, focused symptom follow-ups, healthcare scope checks, local neighbourhood discovery and a longer PDF review path. Verification passed 58 backend tests, eight frontend tests, the production build and the fictional Edge journey. Intent held at 34/34, OCR at 30/30 serially, and frozen retrieval at 0.5667 precision@3, 0.80 recall@3 and 22/22 citation integrity. The [refinement report](docs/V051_REFINEMENT_REPORT.md) records the observed load results, browser evidence and remaining clinical, data coverage and platform limitations.

## V0.5.0 Track B closed

Application development is frozen at the standalone, loopback-only fictional-data research PoC. The release rerun passed 51 backend tests, eight frontend tests and the production build. Track B's frozen results were 34/34 intents, 30/30 printed OCR rows on the serial repeat, 0.5667 retrieval precision@3, 0.80 recall@3 and 22/22 citation integrity. Concurrent OCR scored 26/30. English speech recognition matched 1/3 synthesized phrases exactly. Clinical safety, complete multilingual coverage and clinical accuracy remain unvalidated. [Final closeout](docs/TRACK_B_FINAL_CLOSEOUT.md)

## Track A paused after A1

Read-only checks confirmed 3,355 retrieval proofs, 2,224 held instruction candidates, 18 synthetic engineering fixtures and zero approved medical training examples. The archive similarity screen found a matching excerpt across the historical training and evaluation partitions.

The next authorized session starts with an owner decision on the synthetic text mechanics experiment, then section 4, step 1 of the A1 feasibility report. Preflight confirms zero charge, hardware, exact versions, model terms and private checkpoint storage before acquiring weights or running an experiment. The preferred 27B Multimodal trial requires a confirmed no-charge GPU with at least 24 GB nominal VRAM. MedGemma 2 E4B is the preferred smaller fallback. [Dataset audit](docs/TRACK_A_A1_DATASET_AUDIT.md) · [Exact resumption point](docs/TRACK_A_A1_FEASIBILITY.md#4-proposed-qlora-mechanics-experiment)

## V0.4.2

Eligible general chat and live public lookups now route automatically on fresh sessions. The server still honors the optional local-only setting and keeps private medical requests on-device.

The four-role Edge run covered session privacy, conversation rename and search, Tamil emergency guidance, internal booking, shared report access and operator status. The held-out intent run scored 33/34, compared with 23/34 for the deterministic recognizer. Live MedGemma, Windows English WAV playback and Europe PMC were verified. The opted-in Groq request used the local fallback. [Implementation and limitations](docs/V042_IMPLEMENTATION_REPORT.md) · [Measured evaluation](docs/COMPREHENSIVE_EVALUATION.md)

## V0.4.1 Track B

The current implementation adds validated local planning, grounded medical explanations, phone-photo upload handling, named directory searches, clearer result provenance, Tamil entry points, and two connected local fictional accounts. The live browser journey checked Tamil emergency guidance, a patient’s confirmed internal booking, the matching doctor schedule, a shared report and an existing draft. The current suite passed 38 backend tests, six frontend checks and the production build. The installed MedGemma model generated a live shared-report explanation. The configured Groq service rejected access and the on-device fallback generated a live reply.

[Track B report](docs/TRACK_B_COMPLETION_REPORT.md) · [Intent evaluation](docs/INTENT_ROUTING_EVALUATION.md) · [Integration review](docs/API_MCP_INTEGRATIONS.md)

## V0.4 chat and portal refinement

The V0.4 browser run exercised natural-language requests and PDF, PNG and JPEG uploads. Private charts and document processing used local services. The patient and doctor portals use the archived Core layouts and Simple’s appointments, records, measurements, notifications and review queues. The reference screenshots came from the research archive and the relevant historical components came from the preserved Git bundle.

The V0.4 Edge run covered keyboard input, attachment preview and removal, stop and retry, appointment and care-plan synchronization, and all four roles. The V0.3 Edge regression passed guest transfer, Hindi emergency guidance, credential review, booking and follow-up. Groq and the installed `medgemma2:e4b` both responded in the same live test conversation using fictional and public prompts. [Verification report](docs/CONVERSATIONAL_E2E_TEST_REPORT.md)

## V0.4 chat-first integration

Guest and patient sessions open in the assistant. Versioned cards use the existing authorized application APIs for local record views, report handling, measurements, care coordination, clinical review and admin operations. Recurring tasks and appointment alerts remain local. Groq general chat and optional operator-managed Ollama medical assistance are separately configurable. [Current verification](docs/CONVERSATIONAL_E2E_TEST_REPORT.md)

The initial V0.4 verification recorded 27 backend checks, five frontend checks, the production build, both V0.3 and V0.4 Edge journeys, live Groq including native hospital search, and the frozen retrieval and printed OCR suites. The Ollama listener was unavailable for that run. Printed OCR recovered 28/30 exact rows, including seven of nine in its three-page scan.

## Core retirement

The [retirement report](CORE_RETIREMENT_REPORT.md) records the verified private Core Git bundle, historical references, research archive and Wikimedia copies on E:. The archived registry retained all 85,669 metadata entries. Privacy-held payloads and unresolved rights items are listed separately. Simple's four-role Edge journey, live Groq, local RAG and OCR, and dataset preparation passed with Python and Node file access to Core blocked.

## V0.3 local product integration

Implemented loopback administration, revision-bound credential review, consented guest transfer, account recovery, registered doctor filters, consultation clarification/reassignment/closure, profile timelines, private draft history, scheduled care tasks and local backup/restore. Source and medical records remain in the existing standalone architecture.

The V0.3 verification includes 22 backend tests, five frontend checks, the production build, Windows Edge journeys through the four roles, a database migration on a read-only source snapshot, a real restart with missed-task catch-up, verification of 102 assets, and live Groq smoke tests with fictional/public prompts. The fixed retrieval suite maintained precision@3 of 0.4667 and recall@3 of 0.80. Printed OCR recovered 27/30 exact rows, including all rows in the blurred and printed cursive regression fixtures.

The [test report](docs/END_TO_END_TEST_REPORT.md) records the results and limitations. The [completion checklist](docs/PRODUCT_COMPLETION_CHECKLIST.md) and [gap analysis](GAP_ANALYSIS.md) track gaps including validated handwriting and Hindi terminology, representative clinical evaluation, broader evidence contradiction handling and live optional Ollama coverage. The historical results below remain available for comparison.

## Dataset and runtime consolidation

The independently managed inference path is in place. The packaged Ollama copies and installer were moved out of the application and Core runtime paths into a reversible quarantine. A blocking automatic approval review requires exact confirmation before permanent deletion. The migration moved 15,289,209,557 bytes and recovered zero bytes. Core’s evaluation logs, the user-profile identity files and the original references are retained. [Migration and moved paths](DATASET_MIGRATION_REPORT.md)

| Verification | Observed result |
| --- | --- |
| Installed references | The existing bundle passed verification with 102 files, covering 498,149,189 bytes. An isolated one-time rebuild from Core also produced 102 verified files with no packaged inference. Ten OCR documents and eight original Model cases were copied and verified against the pinned 13-file receipt. The old bundle receipt and historical results are retained. |
| Corpus and preparation | Audited 85,669 Core registry entries. The installed proof database carries 3,355 retrieval-only passages. The 2,224 historical candidate examples are held, and the number of cleared training records is zero. The offline CLI ran on a two-row synthetic smoke set with the installed tokenizer and produced one held-out example, one rights hold and an empty training export. |
| Windows startup and Groq | The launcher started only Vite and FastAPI. The configured Groq model answered the fictional direct and follow-up questions and used the native hospital-search tool. Local evidence returned three fingerprinted citations. Delhi and Bengaluru each supplied 12 live map entries. |
| Browser | Edge covered 32 primary pages at mobile and desktop sizes, plus guest tracking, terminology, report review, shared charts, sample sign-ins, booking, draft review and acknowledgement. A cold evidence request timed out while parallel benchmarks were running. The sequential retry and the independent live evidence checks passed. |
| Optional local inference | Started with Ollama selected and its configured endpoint absent. Readiness and local citations worked, while general chat returned an actionable 503. No Ollama process or listener appeared. Mock tests also covered a running endpoint with a missing model. |
| Independence and preservation | Hybrid retrieval and offline discovery passed with reads from Core, Gateway and Model blocked. The existing application database hash, account and record counts and SQLite integrity matched the pre-change baseline. The isolated launchers shut down. |
| Automated checks | All 18 backend tests passed. Dependency checks, TypeScript, Vite production build and browser script syntax passed. |

The [gap analysis](GAP_ANALYSIS.md) retains V0.2’s OCR regressions and engineering-vs-clinical evaluation boundaries. The [consolidated roadmap](ROADMAP.md) separates application work from the gates before model training. No model replacement was activated.

## V0.2 refinement

The role-based workspaces now use shared navigation, and the overview screens display real visits, sharing requests, reports, measurements and notifications from the API. Guests can use session-only tracking and report review. Patients can select their active family profile in record chat. Doctors review shared charts, summaries, care plans and follow-ups through the existing consent and revision checks. The two requested sample sign-ins require explicit local enablement and a loopback client.

| Verification | Result |
| --- | --- |
| API and backend integration | Expanded from six to fourteen tests. The tests cover normal and local-only registration and login, session revocation, family grants, record-context isolation, appointment and review permissions, draft rejection and approval, reminders, report handling, citation integrity, OCR fallback routing and table segmentation. |
| UI and browser | TypeScript and the Vite build passed. Edge exercised 32 primary pages at 1,365 and 390 pixels, with visual inspection at both widths. It used both requested sign-ins, saved temporary guest data, reviewed reports, generated and approved a private summary, booked an appointment, and acknowledged the released item. |
| Windows clean source install | Installed Python and npm packages into an empty application copy. A code-only start initialized SQLite, returned the health status through Vite, served the included reference card and abstained when the external index was unavailable. A second start used the full pinned Python dependency list and the authorized asset root. |
| Restart | FastAPI completed shutdown and the test listeners closed. A full restart preserved the browser-created appointment, measurement, reviewed report, approved draft acknowledgement and source citations. |
| Provider and directory | The configured Groq model answered a fictional two-turn exchange, recovered the fictional name and selected the hospital tool. Delhi and Bengaluru each returned 12 live map entries. Local evidence returned fingerprinted citations. |
| Asset integrity | Verified all 141 files in the authorized local bundle. A small transfer fixture passed installation, and an equal-size modification failed verification. The code-only checkout and the runtime with the verified bundle needed no Core, Gateway or Model repository. |

### V0.2 retrieval comparison

The expanded screen uses ten positive queries and two unsupported queries with fixed topic labels. Recall measures coverage of expected topics at rank three. nDCG credits the first retrieved source for each distinct expected topic. The grounding check counts correctly labeled sources that contain the expected terms in the displayed excerpt. Citation integrity checks source URL, locator and content hash. The opposition control is fictional and tests literal negation between separate source documents.

| Metric | V0.1 | V0.2 |
| --- | ---: | ---: |
| Precision@3 | 0.367 | 0.467 |
| Topic Recall@3 | 0.50 | 0.80 |
| MRR@3 | 0.50 | 0.75 |
| Topic nDCG@3 | 0.449 | 0.763 |
| Verified citation integrity | 27/27 | 23/23 |
| Evidence with expected terms | 11 | 14 |
| Unsupported queries returning results | 1/2 | 0/2 |
| Literal opposition control | Missed | Flagged |
| First query | 14.18 s | 11.96 s |
| Warm median | 1.44 s | 0.23 s |

These results describe one Windows workstation and a fixed engineering screen. Evidence term matching does not establish clinical relevance or claim entailment. The earlier release results use a different retrieval set and are retained below.

### V0.2 OCR comparison

Both releases processed the same eight fictional documents, including a two-column table, a printed prescription and a three-page scanned PDF. Exact rows require the correct test name, value, unit and reference range. The separate forced-Paddle comparison measures the OCR worker directly on three scanned pages.

| Metric | V0.1 | V0.2 |
| --- | ---: | ---: |
| Exact structured rows | 22/30 | 24/30 |
| Exact numeric values | 22/30 | 28/30 |
| Exact units | 24/30 | 30/30 |
| Exact reference ranges | 22/30 | 24/30 |
| Exact printed medication and strength | 1/1 | 1/1 |
| Mean character error rate | 5.56% | 0.49% |
| Mean word error rate | 8.13% | 3.33% |
| Automatic mode median document time | 17.23 s | 14.80 s |
| Forced Paddle, one three-page document | 64.76 s | 37.22 s |

The rotated fixture held its result. The blurred and cursive-type fixtures lost one and two exact rows respectively. The automatic three-page scan improved from three to six exact rows. Six V0.2 rows contained an incorrect literal field, and the app retains source text and review controls. Cursive type is a printed font. Actual handwriting and representative clinical reports remain unvalidated. [V0.2 per-case results](docs/evaluation/v02-comparison.json)

The separately supervised Windows OCR worker processed all three forced-Paddle pages in 35.3 seconds within the application timeout. The independent test app's SQLite integrity check returned `ok` after restart, with no guest uploads carried into the patient account.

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
