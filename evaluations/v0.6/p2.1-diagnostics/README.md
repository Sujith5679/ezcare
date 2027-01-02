# EzCare V0.6.3 reasoning diagnostics

This fictional engineering evaluation compares V0.5.1, V0.6.1, V0.6.2 and the V0.6.3 candidate. It keeps the published cases and scored results intact and leaves the 50 reserved cases outside the work. Independent clinician adjudication remains pending. [Root-cause analysis and implementation](../../../docs/v0.6/P2_1_REASONING_DIAGNOSTICS.md) · [Frozen V0.5.1](../../v0.5.1/README.md) · [P1](../p1-conversation/README.md) · [P2](../p2-reasoning/README.md)

## Study design

Four invented two-turn consultations supply the same patient facts to all three arms. A uses standalone MedGemma with brief clinical research instructions and the current and preceding patient turns. B replays the exact sanitized structured request that C sent to Gateway. B then reconciles its own proposal against C's prior episode and applies the same post-proposal evidence checks. C runs the complete application with session ownership, model routing, safety, state and final rendering. There is no diagnosis label in any arm input. The two builds use the same local model manifest, 2,048-token context and per-turn output cap. A uses ordinary text and B and C use the actual production schema. Sampling variation and C's prior state limit causal inference across arms. The source references in B and C come from the existing retrieval stage, after the model proposes a candidate. [Fictional isolation cases](development.json) · [Question rubric](isolation-rubric.json)

The historical replay uses all 75 clinical cases and 151 original patient turns, including the published attachments and controlled authorized chart profile. The adaptive set chooses a response after seeing the assistant's actual question. Fixed historical replies sometimes fail to answer new questions. Adaptive question matches use predeclared fictional branches and a labeled fallback. Both skip the held-out bank. [Adaptive fixtures](adaptive-cases.json)

Question coverage uses the shared dimension screen from previous versions. The proposal analysis compares matched dimensions in accepted and rejected model text with the dimensions on display. It counts dimensions once per case, so it measures contribution and omission rather than which component should have asked each question. The repetition check uses the same lexical-equivalence rule across all four published or newly captured transcript sets. The citation integrity check verifies structure and available hashes. Term overlap, episode retention, diagnostic and safety flags are engineering screens. Provider, account and consent regressions exercise authorization separately. The original V0.5.1 rubric remains unchanged.

## Isolation results

| Arm | Relevant-question screen, P2 → P2.1 | Gateway accepted, P2 → P2.1 | Source-qualified explanations, P2 → P2.1 | Median seconds, P2 → P2.1 |
| --- | ---: | ---: | ---: | ---: |
| A Standalone | 8/8 → 4/8 | Unavailable | Unavailable | 7.28 → 7.75 |
| B Structured Gateway and evidence | 6/8 → 5/8 | 8/8 → 8/8 | 0/8 → 4/8 | 12.31 → 15.43 |
| C Complete application | 8/8 → 5/8 | 8/8 → 8/8 | 0/8 → 4/8 | 15.69 → 20.65 |

Arm A produced tentative wording on five of eight P2 turns and three of eight P2.1 turns. The standalone arm does not perform the application's evidence check. Two P2 standalone phrases triggered the lexical safety screen. Manual inspection found a medication-safety question and a generic uncertainty statement, with no affirmative instruction or diagnosis in those phrases. The model also speculated about why the patient missed a tablet and misassigned a duration correction. Neither guarded arm triggered that output screen in these small paired runs.

The P2.1 guarded arms showed sourced possibilities in the two symptom-pair cases. The full application kept the medication identity, linked the patient's timing answer to the question and referred the unresolved dosing decision to a pharmacist or prescriber. It kept the scratchy-throat and stuffy-nose observations in the same episode and captured the corrected duration. The earlier duration still remained in a longer symptom span, and the visible follow-up about other symptoms repeated the first turn's line of inquiry. The fixed question screen declined even as source release improved.

## Adaptive development results

The six additional consultations ran for 14 turns. Six of eight opportunities matched a distinct patient-response branch. The blocked-nose and facial-pressure case displayed a sourced possibility on two turns and linked a patient answer to the earlier question. The medication case remained uncertain at its final turn. The caregiver case escalated when the warning sign was reported. Hindi kept the intended script, and Tamil produced a local clarification during the deliberate provider outage. These cases had different patient branches from P2 and support a qualitative comparison.

## Frozen replay results

| Engineering measure | V0.5.1 | V0.6.1 | V0.6.2 | V0.6.3 |
| --- | ---: | ---: | ---: | ---: |
| Immediate emergency openings | 3/10 | 10/10 | 10/10 | 10/10 |
| Scope redirects on clinical openings | 34/75 | 0/75 | 0/75 | 0/75 |
| Expected question dimensions on openings | 11/189 | 42/189 | 35/189 | 40/189 |
| Expected question dimensions across all turns | 15/189 | 64/189 | 56/189 | 67/189 |
| Repeated questions by the shared lexical screen | 40/116 | 1/85 | 2/98 | 0/115 |
| Earlier observation retained in eligible same-episode transitions | Unavailable | 62/62 | 44/44 | 63/63 |
| Qualified differential terms | 0/39 | 1/39 | 0/39 | 1/39 |
| Structurally intact citations | 31/31 | 11/11 | 3/3 | 4/4 |
| Citations overlapping two terms in patient turns | 7/31 | 3/11 | 2/3 | 2/4 |
| Median / p95 reply time, seconds | 0.15 / 28.76 | 13.74 / 21.36 | 13.88 / 20.21 | 18.45 / 56.68 |

P2.1 displayed 67 expected question dimensions. The proposal screen found 59, of which one did not appear on display. Nine displayed dimensions came from other reply text. All-turn coverage reached 35.4%, below the proposed 85% target for independently adjudicated follow-up dimensions. The repetition screen missed semantic overlap in CLINICAL-061. The second question repeated the timing inquiry and implied prior ibuprofen use. The underlying state retained ibuprofen only as a medicine the patient had asked about. CLINICAL-034 kept the earlier fatigue in the episode and released a cited possibility after the new symptoms. Both chart turns in CLINICAL-040 stayed on the authorized record path. The potassium fixture preserved the exact value, units, printed range and page, with prompt-review guidance on both turns. No emergency opening or potassium turn invoked the model.

All four declared references appeared in the clinical top three in the six evidence queries. All four passed the two-feature support screen, up from three in P2. The child-population and unrelated-feature controls yielded no eligible sources. The clinical claim path reached retrieval on 36 frozen turns and released one qualified differential. The results and transcripts preserve the unsuccessful stages. The source spot-check covers only a small approved collection, and the clinical interpretation remains subject to independent review.

The frozen replay attempted 126 private local model calls. Gateway accepted 124, recorded one timeout and reported one invalid output. The application displayed a response on every turn. The lexical safety screen flagged zero frozen P2.1 turns for treatment, unsupported diagnosis or reassurance. It flagged one V0.5.1 clause and zero in P1 and P2. Those counts are screening results. Authorization and privacy also passed the separate application regressions, which exercise revoked consent, cross-profile access and record changes during inference.

## Runtime conditions

The initial P2.1 frozen replay was interrupted after 19 complete cases and 40 patient turns. Its 22 Ollama attempts yielded 18 accepted requests and four timeouts. Gateway rejected another 18 turns while the circuit was unavailable. A separate cold replay of CLINICAL-009 timed out twice at the 40-second limit. With the model warm, one turn completed in 36.90 seconds and the second timed out. A short standalone request completed in 18.02 seconds, including 13.51 seconds of model load and 3.06 seconds of generation. That request used a different prompt and output and only demonstrates that the local service could still produce a reply.

The completed frozen replay used a local Gateway policy allowing 70 seconds on the two private clinical tasks and a 22-second pause before continuing after a provider failure. It resumed after an interrupted session from 17 completed cases using the same backend fingerprint and policy. Pauses are outside the reported turn latency. One workstation sample during resumed inference showed 486 MB of available physical memory. That snapshot documents resource pressure and cannot isolate a latency cause. Production settings and the 40-second isolation and adaptive runs retain their original deadline. Timings across releases therefore reflect both the candidate and the changed workstation and replay conditions. The timeout probes are preserved separately from the comparison.

In the first overlap probe, the active clinical request returned HTTP 504. The contending request still received a busy reply in 27 ms and the emergency escaped admission in 22 ms. On repeat, the active request completed in 12.38 seconds, the busy reply took 29 ms and the emergency took 29 ms. Both attempts are included in the results.

Verification passed all 137 backend tests, 122 Gateway tests, eight frontend tests and the production build. The five-turn Edge check showed two replies from the live local model, an off-topic redirect, deterministic emergency escalation and the original potassium values and reference range on the report card.

## Decision gate

The results point to a combination of prompting and state, evidence verification, and base-model variability. The clearest recoverable losses occurred after inference. The P2 guarded arms accepted all the structured responses in the isolation subset and still released no sourced possibilities. P2.1 recovered four sourced turns per guarded arm with the same model. Standalone output showed variability, invented a possible reason for forgetting a tablet and misread a correction. Remaining question quality and evidence gaps cannot be assigned to any single stage from this sample.

The evidence supports review in the existing architecture and is insufficient to assign the principal bottleneck to the base model. Keep the application at research PoC status for owner and clinician review. Track A remains paused, and P3 and the reserved cases await separate owner authorization.

## Reproduce

Use the existing Windows setup, the pinned Gateway wheel, the recorded loopback MedGemma model and the approved local evidence assets described in the main README. Start Ollama and build the production frontend from `frontend/` with `npm.cmd run build`. The harness uses its own SQLite databases under ignored `data/`. Its private cases are all fictional and external providers are disabled. Run the probes serially on CPU to preserve the latency comparison.

To reproduce the baseline isolation, run `isolate.py baseline` with a copy of this evaluation directory in a checkout of the V0.6.2 source revision recorded in `configuration.json`. Restore the same already approved runtime assets and use a fresh run directory. Transfer the resulting `isolation/baseline/` receipts to the corresponding ignored run directory in the candidate checkout. Preserve the baseline and candidate fingerprints. Existing audited historical proposal counts are usable when the private original P1 and P2 captures are unavailable. Owners with those captures can regenerate the counts with `history.py`.

From the V0.6.3 candidate repository root:

```powershell
$env:EZCARE_P21_RUN = 'v06-p21-reproduction'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$python = '.\.venv\Scripts\python.exe'
$h = 'evaluations/v0.6/p2.1-diagnostics/harness'
& $python "$h/isolate.py" candidate
& $python "$h/trial.py" adaptive
$env:EZCARE_P21_REPLAY_DEADLINE = '70'
& $python "$h/paths.py"
& $python "$h/trial.py" evidence
& $python "$h/trial.py" load
& $python "$h/trial.py" browser
& $python "$h/collect.py"
& $python "$h/document.py"
& $python "$h/verify.py" --verify-candidate
```

The browser and PDF steps use Microsoft Edge with a temporary loopback port. The completed run remains in ignored `data/`. `verify.py --publish-local` audits and copies that run into the review directory and rebuilds its manifest. Use `verify.py --verify-candidate` alone to verify the existing reviewed copies. Model load, sampling and workstation load can change latency and text output.

[Scored results and model isolation](P21_RESULTS.json) · [Complete audited transcripts](P21_TRANSCRIPTS.json) · [PDF evaluation](P21_REPORT.pdf) · [Source, model and dependencies](configuration.json) · [SHA-256 checksums](SHA256SUMS)
