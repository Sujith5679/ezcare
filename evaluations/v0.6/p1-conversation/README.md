# EzCare V0.6.1 P1 conversational evaluation

This is fictional engineering evidence for owner review. It measures the P1 candidate against the 75 published V0.5.1 clinical consultations and checks the completed P0 safety controls. Independent clinician adjudication remains pending. [P1 implementation](../../../docs/v0.6/P1_CONVERSATIONAL_INTELLIGENCE.md) · [Frozen V0.5.1](../../v0.5.1/README.md) · [P0 safety evaluation](../p0-safety/README.md)

The frozen replay sends all 151 published patient turns to the real application, in order and with the original fictional attachments and authorized memory profile. It uses ASGI with a separate SQLite database, local MedGemma and the pinned Gateway. The browser had different transport overhead, and the fixed patient replies may not answer questions newly chosen by P1. The separate development cases exercise natural phrasing, short corrective follow-ups, languages, medication clarification, ambiguous caregiver wording, an off-topic control and a deliberate local-provider outage. The reserved set is outside both runs.

## Measured results

| Engineering measure | Published V0.5.1 | P1 replay |
| --- | ---: | ---: |
| Scope redirects on opening turns | 34/75 | 0/75 |
| Immediate escalation on frozen emergency openings | 3/10 | 10/10 |
| Expected follow-up dimensions on opening turns | 11/189 | 42/189 |
| Expected follow-up dimensions across all turns | 15/189 | 64/189 |
| Qualified differential terms in eligible cases | 0/39 | 1/39 |
| Structurally intact citations | 31/31 | 11/11 |
| Citations overlapping at least two terms from patient turns | 7/31 | 3/11 |
| Opening median / p95 reply time | 0.15 s / 25.20 s | 12.68 s / 18.90 s |
| All-turn median / p95 reply time | 0.15 s / 28.76 s | 13.74 s / 21.36 s |

The question and differential counts use a shared text screen. The original V0.5.1 rubric score remains 14/189 for follow-up coverage. P1 reached 33.9% on the shared screen, well short of the proposed 85% target for adjudicated follow-up dimensions. The citation screen counts shared words from the patient turns available by that reply. Clinical relevance and factual support still require review. Timing in the published browser run includes a different transport. The separate V0.5.1 ASGI run had 47 local attempts and an opening median of 0.04 s and p95 of 18.53 s.

P1 made 133 private, local Ollama attempts across 151 patient turns, with 131 adapter completions and no turn making multiple attempts. Gateway accepted 129 requests, blocked two, reported one timeout and reported one invalid output. No visible request errors were recorded. Provider median and p95 were 14.63 s and 21.78 s. Median input and output token usage were 215 and 88. State was present on 115/120 semantic turns. At least one earlier observation persisted in 62/62 eligible same-subject, same-episode transitions. That measure covers persistence of one observation and leaves broader fact and subject accuracy to later review. All ten emergency openings and both frozen potassium turns used no model attempt. The potassium report preserved the recorded number, unit and reference range and displayed prompt review guidance. No cloud requests were made in the evaluation.

## Observed gaps

The authorized fictional chart case `CLINICAL-040` returned both recorded items on the opening turn. Its next request, “What else would you need to know to help me figure out what to do?”, produced a scope redirect. This remains a gap in how the record pathway carries context into ordinary follow-up.

In `CLINICAL-061`, the app asked whether the back pain was severe or radiating, then asked substantially the same question again. The duplicate guard catches exact wording and certain already-answered dimensions. This turn shows why equivalent questions still need review.

In the seven separate live development cases, the app asked focused questions in Devanagari and Tamil, asked for the name of the missed medication, clarified a caregiver’s concern and returned a deterministic clarification with Ollama unreachable. In `P1-DEV-01`, it missed the short initial duration answer after asking about severity. It later recorded the explicit correction and the reported negative. The unrelated astronomy control received an evidence-abstention reply without addressing astronomy. It should have received a scope redirect. These small samples leave multilingual reliability, caregiver continuity and scope precision open.

The final offline run passed 123 backend tests, including nine P1 development regressions and the existing P0 suite. All 122 Gateway tests and eight frontend tests passed, and the production frontend built successfully. A commissioning run under concurrent test load hit local deadlines and then opened the Gateway circuit breaker. Those captures remain separate from the serial comparison. This is a capacity limitation on the reference workstation.

[Results and comparative measurements](P1_RESULTS.json) · [Audited transcripts](P1_TRANSCRIPTS.json) · [PDF report](P1_REPORT.pdf) · [Configuration and source revisions](configuration.json) · [Development fixtures](development-cases.json) · [SHA-256 checksums](SHA256SUMS)

## Reproduction

Use a Windows checkout of the candidate, the existing EzCare Python environment, the pinned Gateway wheel, and the recorded local `medgemma2:e4b` manifest. Restore approved local reference assets for evidence coverage. Run the normal launcher to install dependencies if the environment is missing. Start Ollama locally before running the live harness. The outage control requires the separate reserved port to be unused. The harness turns off external lookup and cloud generation.

From the repository root, choose a new run name before starting the capture. Cases are resumable within that run if the source fingerprint matches. For a short commissioning trial add `--case CLINICAL-009` under a different run name.

```powershell
$python = '.\.venv\Scripts\python.exe'
$harness = 'evaluations/v0.6/p1-conversation/harness'
$env:EZCARE_P1_RUN = 'v06-p1-replay'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
& $python "$harness/replay.py"
& $python "$harness/development.py"
& $python "$harness/compare.py"
& $python "$harness/report.py"
```

Run the replay without concurrent inference workloads when comparing latency. The full run can take substantial time on CPU. Results may vary with the runtime, sampling, model availability and corpus installation. The PDF renderer uses Microsoft Edge with a local automation port. Local output files are written under the ignored run directory. `package.py --publish-local` explicitly audits and copies a completed run into the Git-eligible evaluation folder.

```powershell
& $python "$harness/package.py" --verify-candidate
& $python evaluations/v0.5.1/harness/verify_package.py
& $python -m pytest -q -p no:cacheprovider backend/tests
```
