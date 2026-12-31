# EzCare V0.5.1 refinement and verification

V0.5.1 is a local, fictional-data research PoC candidate for owner review. The frozen `v0.5.0` tag resolves to `0587c39f6e82fd31b29971b24ebf5436d8ac77e1`. This iteration uses the existing Windows launcher, React frontend, FastAPI service, SQLite records, LangGraph and typed tool registry. Clinical safety, performance and usability require independent validation before any real care use.

## Findings from V0.5.0

| Reported gap | Reproduced cause or result | V0.5.1 behavior |
| --- | --- | --- |
| Personal health questions did not use the chart | The saved conversation held short dialogue and prior tool selections. “What health problems am I facing?” went to general local generation and returned a generic answer in a fictional patient session. | Specific chart questions select the appropriate records for the authorized active profile and show their provenance and date. |
| Tiredness and fever produced unrelated evidence | The opening went through general evidence lookup. A local replay selected an infection chapter, a dental COVID-19 paper and a neonatal herpes case. Matching a symptom word could give evidence a high rank despite the paper’s population and topic. | Personal symptom turns ask for the measured temperature and duration and retain those answers on the next turn. The fever exchange cites a general MedlinePlus reference and preserves uncertainty when asked about dengue. |
| `?4` lost its reference | Continuity depended on recognized textual follow-ups and earlier tool selections. A number alone did not identify a page, form input, or reading. | The assistant uses the preceding report or symptom context when available. It suggests page 4 only when the selected report has that page. With no context, it asks for a label or unit. |
| Programming and visual prompts reached general chat | Neither the programming example nor “Visualize the effects of low vitamin D” had a dedicated path. The offline baseline probe returned 503 for both. | The programming request is redirected before inference. The vitamin D request renders a text explanation and semantic ordered diagram grounded in an NIH source. |
| Whitefield required an exact configured place | V0.5.0 prompted for a public area even though the question supplied Whitefield. The directory supported preset city centres and coordinate entry. | Search resolves sufficiently supported neighbourhoods using the installed India map snapshot. Whitefield returned sourced hospitals. The Kadugodi dermatology query resolved the area and reports any shortage of mapped specialty tags. |
| Full check-up or interactive report rejected | The baseline rejected a 50-page file with its six-page ceiling. Validation rejected any AcroForm or annotations, including simple printed-value widgets. | The worker read a 50-page fictional PDF containing selectable lab tables, a rotated scanned page and a supported static field. It kept each page and returned the exact original. The 51-page and active-content fixtures were rejected. |
| Long upload cancellation | In a candidate probe, closing the client request through the launcher left the OCR job active for more than 10 seconds. | The stop buttons send a cancellation signal scoped to the originating session and upload. Both chat uploads and direct report uploads then returned 499, cleared progress and left no unfinished report. A second guest could not cancel the first guest’s upload. |

The isolated baseline reproduction is in ignored `data/audit/v051/baseline.json`. The existing Track B measurements and their caveats remain in the [V0.5.0 closeout](TRACK_B_FINAL_CLOSEOUT.md).

## Conversational and evidence workflow

1. Deterministic emergency handling runs first. Explicit out-of-domain requests and attempts to override instructions are redirected. The assistant also handles greetings and common questions about EzCare’s consent, PDF handling and clinician approval. Ambiguous workspace requests can use the existing bounded local planner. Scope matching is conservative and predominantly English.
2. The backend resolves the active family profile, current owner or caregiver permissions, and local record consent. It selects source records for the requested category. The server rechecks profile access before committing the turn. Clinical writes use the existing role, scope and revision-bound confirmation or approval.
3. Personal symptom handling carries a compact snapshot of explicit observations such as symptom category, duration, temperature and units. It asks for missing or ambiguous information. Suspected emergencies and recognizable warning signs get deterministic escalation. A question about dengue in the tested sequence explains that fever and tiredness alone cannot distinguish its cause. [MedlinePlus fever reference](https://medlineplus.gov/ency/article/003090.htm)
4. Public medical education uses the existing lexical, semantic and reranking paths. The new patient-facing filter checks medical topic overlap in title and excerpt, applies title-based population and specialist filtering, and prioritizes reviewed educational and guideline sources when present. Established normalization, bilingual aliases, compound-query variants and duplicate suppression still apply. Canonical document and span fingerprints and near-identical excerpt filtering control duplication. A literal-opposition check retains the conflicting sources with an uncertainty message. Sparse or unsupported results abstain.
5. MedGemma can select relevant claim IDs from eligible sentences. The reply builds a short answer from the linked claims and retains the source spans. The software checks that these statements trace to their source text. Broad generated paraphrases, general medical entailment and implicit disagreement still need clinical evaluation. The vitamin D diagram uses curated general education and carries no patient measurements. [NIH Office of Dietary Supplements](https://ods.od.nih.gov/factsheets/VitaminD-Consumer/)

Guests and patients share the main chat UI. Private health questions, chart results and reports route locally. Eligible public healthcare dialogue can use the existing Groq adapter or configured local fallback. The dedicated fictional clinic disables Groq and live directory lookups. Basic scope, memory, symptom and visualization flows work without either model. Enter sends a message, Shift+Enter adds a line, and the existing typed cards, retry and progress indicators remain available.

## Persistent memory and record lifecycle

| Record class | Selection and provenance |
| --- | --- |
| Profile, allergies, conditions and medications | Read the selected profile and user-entered records. Distinguish current, historical, resolved, unconfirmed and unspecified states. Older notes default to unspecified observations. |
| Reports and measurements | Read reviewed reports and recorded measurements. Retain printed values, units, source pages, reference ranges and corrections. Trend charts use authorized, same-unit data. User review confirms the transcription state. Clinical validity requires separate review. |
| Consultations, care, reminders and notifications | Read internal booked visits, consultation records, explicitly approved drafts, recorded tasks and account notifications. Patient-specific notifications are scoped to their account. |
| Conversation continuity | Use minimal local context and previous topic or tool selections. Store explicit symptom observations as patient-reported context. Use the timeline to add, inspect, edit and delete durable personal notes. Delete the conversation to remove its symptom follow-up context. |

Facts retain source, date and profile identifiers in their source records. Chat reads a bounded selection for the current question. It does not automatically submit the entire chart to any model. Family contexts are scoped by the profile identifier. Withdrawing record consent or a caregiver grant clears affected chat context. An explicit registration checkbox transfers the latest guest symptom summary as an unconfirmed note together with the existing temporary report and tracking transfer. The guest transcript does not transfer. The [memory architecture](MEMORY_AND_PROACTIVE_ASSISTANCE.md) explains the boundaries.

## Fictional clinic

From the candidate checkout on Windows, run the launcher. It uses the existing code dependencies and asset restore path. Set `EZCARE_UI_PORT` and `EZCARE_API_PORT` before launching when other services use ports 5181 or 8781.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-demo.ps1
```

| Demo account | Email and matching password |
| --- | --- |
| Primary patient | `demo.patient@ezcare.test` |
| Primary doctor | `demo.doctor@ezcare.test` |
| Administrator | `demo.admin@ezcare.test` |
| Family caregiver | `demo.family@ezcare.test` |
| Dermatologist | `demo.dermatologist@ezcare.test` |
| Cardiologist | `demo.cardiologist@ezcare.test` |

The fixed credentials are intentionally weak and restricted to the explicit demo flag, its dedicated ignored `data/demo-v051.sqlite3` file and loopback clients. Passwords use the usual password hash. The registrar reserves these identities on the normal database. The seed uses a transaction and a marker, checks an existing database before provisioning, and safely exits when it is already seeded.

The seed has six accounts, three related profiles, five consultation relationships and 24 measurements over roughly one year. It includes symptom episodes, four reviewed lab panels, a fictional clinician-authored prescription document, completed, booked and cancelled visits, draft history and approvals, reminders, follow-ups, patient and clinician conversations, sharing and administrator events. Seeded professional credentials are synthetic. The normal account and clinical stores remain outside the demo database.

## Discovery providers assessed

| Source | Assessment and choice |
| --- | --- |
| Installed OpenStreetMap India snapshot | Queries by device coordinates or normalized locality use the existing read-only ODbL directory. A locality is inferred from a compact cluster of tagged healthcare features, optionally biased toward a named city. This provides offline neighbourhood coverage where the installed data is adequate. Small areas, stale listings, duplicate place names and sparse specialties can still need manual refinement. Cards preserve attribution, contact links, directions and source dates. [OpenStreetMap attribution and license](https://www.openstreetmap.org/copyright) |
| Public Nominatim and Overpass | Nominatim’s public geocoding rules limit requests to one per second, require identification, caching and attribution, prohibit autocomplete, and disallow personal or confidential inputs. Its no-account endpoint is a poor default for a healthcare workspace. The existing allowed public-city Overpass lookup remains optional and falls back to the snapshot. Public-instance fair-use guidance gives no service guarantee for the configured French endpoint. [Nominatim policy](https://operations.osmfoundation.org/policies/nominatim/) · [Overpass public service guidance](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) |
| Geoapify | The documented geocoding API requires a project key, has a free allowance and attribution terms, and sends query data to a hosted service. India healthcare specialty completeness, service reliability and benefit over the local map were unmeasured. No adapter was added. [Geocoding documentation](https://apidocs.geoapify.com/docs/geocoding/) · [Free plan](https://www.geoapify.com/free-maps-api/) |
| India ABDM facility and professional registries | HFR and HPR are relevant official lookup sources. The assessment did not establish an authorized public API, stable query quota, or credentials for automated read access. Use the existing official links for manual checks. [Government registry description](https://www.pib.gov.in/PressReleasePage.aspx?PRID=1839609&lang=2&reg=3) · [ABDM integration guidance](https://abdm.gov.in/strapicms/uploads/HIP_HIU_Guidelines_f85df336ec.pdf) |
| MCP | MCP can expose tools backed by an already authorized provider. A future integration needs an identified data source, scoped authorization, credential handling and egress review. No connector had a verified coverage and authorization advantage for this release. [MCP authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) · [MCP security guidance](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices) |

The discovery page accepts a natural query with optional radius, type and specialty filters. Device location requires explicit permission and stays in the local map lookup. Emergency department availability, opening hours and professional credentials need direct confirmation. Only registered EzCare doctors have internal bookings. Public listings offer a sourced contact or directions link. India-wide recall and professional listing completeness were unmeasured.

## Document processing

`EZCARE_REPORT_PAGES`, `EZCARE_REPORT_FILE_MIB` and `EZCARE_REPORT_BATCH_MIB` default to 50 pages, 25 MiB per file and 50 MiB per batch. Their supported maxima are 100 pages, 50 MiB and 75 MiB. Up to three attachments process sequentially. A separate worker checks file type and PDF structure within the process-tree memory boundary. The worker hashes the upload without keeping a second full copy in memory. It reads pages individually and preserves originals, output limits and page-level review status. Chat shows file and page activity. Direct report review shows page results and supports cancellation.

Plain text, checkbox/radio and choice form values are read as inert labels from simple AcroForm widgets with supported structure. JavaScript, external actions, embedded files, XFA, password locks and unsupported annotations are rejected before rendering. Image rendering disables annotations. A long scanned file can exhaust the OCR budget. It may return partial pages and direct the user to the original. Printed columns and static form fields need manual verification. [Multimodal processing and language assets](MULTIMODAL_AND_VOICE.md)

## Verification commands

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider backend/tests -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m scripts.evaluate_v042 --live --output data/audit/v051/intents-frozen.json
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --only rag --output data/audit/v051/rag-frozen.json
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --only ocr --output data/audit/v051/ocr-frozen.json
```

Create the output directory before evaluation. For the browser journey, launch the isolated demo, generate the fictional PDF and run the Edge suite from a second PowerShell terminal. Use the launcher’s actual UI port.

```powershell
New-Item -ItemType Directory -Force data/audit/v051 | Out-Null
.\.venv\Scripts\python.exe -c "from pathlib import Path; from backend.tests.test_v051 import make_report, pdf_fixture; p=Path('data/audit/v051'); image=p/'fictional-lab.png'; make_report(image); (p/'mixed-50.pdf').write_bytes(pdf_fixture(50, report_image=image, form=True))"
$env:EZCARE_UI_PORT='5181'
$env:EZCARE_V051_BROWSER='1'
$env:EZCARE_SMOKE_OCR='data/audit/v051/mixed-50.pdf'
node scripts/browser-smoke.mjs
```

The browser journey saves one fictional report and approves and acknowledges a new fictional clinician draft. Test evidence lives under ignored `data/browser-checks`. The final run `run-YRhfP6` captured the conversation, neighbourhood search, report, clinician decision and administration screens.

## Evaluation results

| Frozen measure | V0.5.0 record | V0.5.1 candidate |
| --- | ---: | ---: |
| Intent recognition | 34/34 | 34/34 |
| Printed OCR, serial | 30/30 | 30/30 |
| Printed OCR, concurrent | 26/30 | 30/30 in one overlapping run with backend tests |
| Retrieval precision@3 | 0.5667 | 0.5667 |
| Retrieval recall@3 | 0.80 | 0.80 |
| Citation integrity | 22/22 | 22/22 |
| Automated tests | 51 backend + 8 frontend | 58 backend + 8 frontend |
| Production build | Passed | Passed |

The candidate also exercised the reported examples, profile isolation and consent revocation, note updates and deletion, explicit guest transfer, reviewed report attribution, a partially unreadable page in the 50-page mixed PDF, rejection of active content, and the connected patient-to-doctor journey in Edge. After a real restart, a previously reviewed original was byte-identical, a guest received no access to it, a two-file chat batch exposed per-file and per-page progress, and `?4` referred to the available page. A live loopback probe explicitly cancelled a 50-page scanned upload in both chat and Medical records. Live model checks returned public healthcare copy and a two-step terminology and medicine tool chain through Groq. Local `medgemma2:e4b` explained an example reading with two references. The first public smoke also exercised local fallback. Receipts are in ignored `data/audit/v051`.

The serial printed benchmark returned zero false rows and an 8.65-second median. The overlapping run also returned zero false rows and took 9.63 seconds median. It was a single overlapping run with an uncontrolled load profile. V0.5.0’s 26/30 contention result still motivates sustained-load verification. The frozen retrieval benchmark uses the unchanged research retrieval preset. Patient-facing ranking and claim grounding require broader representative evaluation.

## Remaining boundaries

- Patient symptom continuity covers a bounded set of patterns. General triage quality, multilingual clinical conversations, safe ambiguity handling and outcomes still need representative clinical review. Domain rules have focused regression coverage and can miss unfamiliar phrasing.
- Independent adjudication of evidence synthesis, contradictory evidence, population relevance, and clinical claims remains open. Medical and handwriting accuracy are unvalidated. Concurrent printed OCR degradation, camera variation, dense multi-page scan completeness and form variation need separate evaluation.
- The Hindi and Tamil interface remains partial. The new symptom flows are primarily English. Spoken English accuracy, installed Hindi and Tamil speech assets, physical microphones and hands-on screen-reader testing remain open. [V0.5.0 voice and evaluation record](TRACK_B_FINAL_CLOSEOUT.md)
- Map data is incomplete and locality origins are estimates. External bookings and remote MCP remain outside the verified local workflow. Use the authorized offline knowledge and OCR assets for reproducible results. [Approved runtime restoration](TRACK_B_FINAL_CLOSEOUT.md#runtime-and-research-recovery)
- Track A stays paused after A1. Its exact restart point is the owner-approved synthetic preflight in section 4, step 1. [A1 feasibility report](TRACK_A_A1_FEASIBILITY.md#4-proposed-qlora-mechanics-experiment)
