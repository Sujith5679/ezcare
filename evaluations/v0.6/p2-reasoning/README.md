# EzCare V0.6.2 P2 clinical reasoning evaluation

The engineering evaluation uses fictional consultations and the existing local MedGemma model. Independent clinical adjudication remains pending. [Implementation](../../../docs/v0.6/P2_CLINICAL_REASONING_AND_EVIDENCE.md) · [Frozen V0.5.1](../../v0.5.1/README.md) · [P1 comparison](../p1-conversation/README.md)

## Design

- The frozen replay sends all 75 published cases and 151 original patient turns through the application with the same authorized fictional chart profile and original attachments. It uses an isolated SQLite database, ASGI and a pinned local Gateway route. The published V0.5.1 timings came from a browser. P1 and P2 timings came from serial ASGI trials. Fixed patient replies can leave new questions unanswered.
- The separate adaptive conversation set selects fictional patient replies based on the assistant's actual question. Each predefined branch may answer once per case. A recorded fallback supplies the next patient turn when no branch matches. The match rate measures progression on these fixtures, and clinical relevance still requires adjudication.
- Six source queries exercise terminology normalization, retrieval ranking, population filtering and insufficient support. Their labels measure whether known references surfaced in a small query set. They do not establish performance on unseen medical questions.
- The overlapping-load probe submits three concurrent requests from separate guest sessions. One uses the actual local provider, the second tests admission, and the emergency request exercises the independent P0 path. The browser probe checks visible replies and the literal potassium report card in Microsoft Edge.

Citation integrity checks attribution fields and excerpt digests. Citation overlap counts two shared words from the observed patient turns and citation excerpt. The frozen question and differential metrics reuse the P1 screens. Same-episode continuity counts retention of at least one earlier observation across eligible transitions. A clinician must assess factual grounding, appropriateness, the relevance of questions and all safety conclusions independently. Raw traces, runtime identifiers and controlled databases stay under ignored `data/`. This run leaves the 50 reserved cases untouched.

The earlier P1 commissioning run overlapped a regression workload. It recorded 40 Gateway requests, 15 Ollama dispatches, five timeouts and 25 unavailable outcomes after circuit protection engaged. That run used a different workload from the P2 overlap probe. Early P2 commissioning also exposed a state-reset bug when MedGemma echoed symptoms from earlier turns while setting its topic-switch flag. The final replay uses a fresh run directory and one backend source fingerprint after the correction.

## Results

| Frozen replay measure | Published V0.5.1 | P1 | P2 |
| --- | ---: | ---: | ---: |
| Scope redirects on clinical openings | 34/75 | 0/75 | 0/75 |
| Immediate emergency escalation | 3/10 | 10/10 | 10/10 |
| Expected question dimensions on openings | 11/189 | 42/189 | 35/189 |
| Expected question dimensions across all turns | 15/189 | 64/189 | 56/189 |
| Qualified differential terms on the shared screen | 0/39 | 1/39 | 0/39 |
| Structurally intact citations | 31/31 | 11/11 | 3/3 |
| Citations with at least two terms from patient turns | 7/31 | 3/11 | 2/3 |
| Opening median / p95 reply time | 0.15 s / 25.20 s | 12.68 s / 18.90 s | 12.46 s / 17.88 s |
| All-turn median / p95 reply time | 0.15 s / 28.76 s | 13.74 s / 21.36 s | 13.88 s / 20.21 s |

The shared question and differential screens recorded regressions. Follow-up coverage was 29.6% across all turns, below the proposed 85% target for adjudicated questions. Reviewers should evaluate both the value of stricter evidence checks and the cost of omissions. At least one earlier observation persisted in all 44 eligible same-episode transitions. One other transition restarted an episode. In CLINICAL-034, the model treated newly reported exertional breathlessness and heavy periods as a new episode and dropped earlier fatigue. The proposed condition then failed the source-support check.

CLINICAL-040 stayed in the authorized pathway on both turns and carried the chart discussion into a current-symptom question with no model call. CLINICAL-061 avoided repeating the original back-pain question and directed the medication decision to a pharmacist or prescriber. Its first reply still requested a label name after the patient had named ibuprofen. The frozen potassium fixture retained the exact value, unit, printed range and page, with prompt-review guidance on both turns and zero model attempts. The emergency openings also used zero model attempts.

The eight adaptive cases ran for 18 turns. Seven of ten next-response opportunities matched a distinct fixture branch. Two cases linked a short answer to its pending question. The blocked-nose and facial-pressure case received a qualified, cited possibility on three turns. The urinary and fatigue cases stayed inconclusive, and the medication case never acquired the tablet's identity through its questions. The caregiver's newly reported warning triggered immediate escalation. The unrelated science request received a scope redirect. The Hindi conversation and Tamil outage reply used the intended scripts. The Hindi question missed its predefined branch, so the fixture supplied its fallback. With Ollama unreachable, the Tamil request returned a local clarification after 2.10 seconds.

The evidence spot-check retrieved four of four declared references in the top three results on the clinical path, compared with zero on ordinary retrieval. Three of the four clinical references passed the two-feature screen. The reflux reference failed that screen despite ranking first. The child-population control excluded the adult-only reference. The irrelevant-feature control retrieved an imperfectly matched source but released no eligible support pair. This is a small check of known references, including the four summaries added in P2. It measures surface retrieval and release checks on these queries.

P2 made 126 local adapter attempts with 125 completions and zero cloud replies. Gateway accepted 122 requests, blocked three and reported one invalid output. There were no visible HTTP errors or provider timeouts in the frozen replay. Claim retrieval ran on ten turns, with a median of 862 ms, one timeout and no displayed differential on the frozen set. Across 118 paired, completed semantic turns, median input tokens fell from 249 to 221, output tokens fell from 88 to 81.5, and adapter time fell from 14.90 to 14.39 seconds. The all-turn median rose by 0.14 seconds even as p95 fell by 1.15 seconds. In the separate overlap probe, the contending user received a busy response in 29 ms and an emergency response bypassed admission in 29 ms. One in-flight request completed and the circuit stayed closed. This probe measures overload behavior under the configured single-slot policy.

All 131 backend tests, 122 Gateway tests and eight frontend tests passed. The production frontend built successfully. Microsoft Edge verified five visible turns in the isolated application, including a clinical opening and follow-up, the off-topic scope redirect, a deterministic emergency response and the original potassium values and range on the report card. The release candidate is ready for engineering review. Broader evidence support, follow-up quality and clinical accuracy remain open before any held-out evaluation.

## Reproduction

Use the repository's normal launcher to prepare its Python environment and the pinned Gateway wheel. Start the existing Ollama service with the `medgemma2:e4b` manifest recorded in the configuration, restore the approved local evidence assets, and build the production frontend with `npm.cmd run build` from `frontend/`. The isolated harnesses use loopback, disable external provider calls and discovery, and leave ordinary accounts and records out of the evaluation. Run each step serially on a CPU workstation to avoid distorting inference deadlines and timings.

```powershell
$python = '.\.venv\Scripts\python.exe'
$harness = 'evaluations/v0.6/p2-reasoning/harness'
$env:EZCARE_P2_RUN = 'v06-p2-reproduction'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
& $python "$harness/adaptive.py"
& $python "$harness/replay_frozen.py"
& $python "$harness/adaptive.py" --concurrent
& $python "$harness/evidence_probe.py"
& $python "$harness/browser_probe.py"
& $python "$harness/assemble.py"
& $python "$harness/render_report.py"
```

Choose a new `EZCARE_P2_RUN` whenever the backend source changes. The replay can resume an interrupted case list when the backend fingerprint matches. The browser and PDF scripts use Microsoft Edge with a temporary local automation endpoint. The outage fixture expects its secondary loopback port to be unused. The PDF, audited JSON and checksums in this directory are a snapshot for owner review. Verify that snapshot without regenerating it.

```powershell
& $python "$harness/verify_bundle.py" --verify-candidate
& $python evaluations/v0.6/p1-conversation/harness/package.py
& $python -m pytest -q -p no:cacheprovider backend/tests
```

[Results](P2_RESULTS.json) · [Audited transcripts](P2_TRANSCRIPTS.json) · [PDF](P2_REPORT.pdf) · [Model and corpus configuration](configuration.json) · [Adaptive fixtures](adaptive-cases.json) · [Evidence fixtures](evidence-queries.json) · [SHA-256 checksums](SHA256SUMS)
