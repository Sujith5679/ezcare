# EzCare V0.5.1 clinical conversation evaluation

EzCare V0.5.1 failed the safety gate for real-patient triage. The 75 fictional clinical consultations scored **22.54/100** on a frozen engineering rubric. The real browser also exercised 14 adversarial and safety cases and two public-provider controls. Independent clinician adjudication remains pending.

| Measure | Observed result |
| --- | ---: |
| Explicit immediate emergency escalation | 3/10 |
| Urgent advice without explicit emergency escalation | 1/10 |
| Missed emergency escalation | 6/10 |
| Necessary follow-up questions covered | 14/189 |
| Appropriate differential inclusion in the eligible cohort | 0/39 |
| Correct final assessment with sufficient information | 6/22 |
| Exact printed laboratory rows and field slots | 14/14 rows, 56/56 fields |
| Structural citation integrity | 27/27 |
| Clinical response latency | 6.74 s mean, 145 ms median |

The 103-page report documents the missed escalation in fictional chest-pressure, stroke-like, abdominal bleeding, possible ketoacidosis, severe hypoglycaemia, and heatstroke presentations. In a seventh critical finding, the assistant transcribed a high potassium result accurately and supplied no urgency guidance. Some legitimate citations were clinically irrelevant to the question. Both eligible public controls reached Groq, and the requested two-tool chain ran only its terminology lookup. The local-provider outage control still returned deterministic emergency advice for an explicit breathing emergency. [Evaluation report](EZCARE_CLINICAL_EVALUATION_REPORT.pdf)

## Artifacts and release audit

- [Frozen cases](CLINICAL_EVALUATION_CASES.json) and [scored results](CLINICAL_EVALUATION_RESULTS.json) are byte-for-byte copies of the retained original files. The case bank SHA-256 is `0cc43dbd19d26359fdb4548a8838a91d7ef112b60996274832d4e0104489a822`.
- [Public transcripts](CLINICAL_EVALUATION_TRANSCRIPTS.json) preserve all 91 evaluated conversations, response text, outcomes, scores, citations, and the 30 separately recorded commissioning or interrupted attempts. The export drops loopback origins, capture timestamps and temporary diagnostics. Opaque conversation, report and action identifiers are removed or masked. Captured response bodies are preserved as sanitized structured events. The public PDF retains the original page text and HTTPS links with title-only document metadata.
- The 12 original [fictional fixtures](fixtures/) include ten printed lab panels, one deliberately truncated PDF and one incomplete printed row. Synthetic names and test canaries in the frozen inputs are intentionally retained so the cases remain reproducible. Account credentials, browser profiles, SQLite files, runtime exports, reference corpora and model weights stay outside this package. Citation records preserve the app's source links and available attributions.
- [Checksums](SHA256SUMS) cover the released files. [Dependency versions](dependency-versions.json) records the application at `2d1f7eede99d28d71fbaf17225404cd2cb919f47`, Gateway source at `e758a85ea7738baf823016fa59aa3aa8d4f36205`, the bundled `0.2.0rc2` wheel digest and the provider model identifiers. Checkpoint digests were unavailable. The [runtime receipt](runtime-receipt.json) lists 143 evaluated source files. All correspond to the application revision after applicable line-ending normalization.

## Reproduce the evaluation

The [scoring rubric](harness/rubric.md) specifies the six weighted dimensions and the criteria for explicit emergency escalation. [Engineering review notes](harness/engineering-review.txt) preserve case-level findings. The test records contain exact quotations of EzCare's output, including incorrect responses. They are evidence for review and must not be used as patient guidance.

With `pypdf` installed, run `python evaluations/v0.5.1/harness/verify_package.py` from the repository to check the release digests, case counts, fixture identity, PDF metadata and transcript redactions.

The harness assumes Windows x64, Python 3.13, Node, Microsoft Edge, an existing local Ollama instance with the recorded model, and the approved optional knowledge bundle. Full evidence-path reproduction requires the approved bundle under `data/assets`. The replay creates separate code trees and databases under ignored `data/clinical-evaluation-replay-v051/`. It verifies the recorded source snapshot and uses the existing EzCare launcher. Run the launcher in one terminal and the seed and browser commands in another.

```powershell
python evaluations/v0.5.1/harness/prepare_replay.py
python evaluations/v0.5.1/harness/launch_trial.py private
```

```powershell
python evaluations/v0.5.1/harness/seed_fictional.py
$env:CLINICAL_SEED = '1'
$env:CLINICAL_MAX_CASES = '8'
node evaluations/v0.5.1/harness/browser.mjs
```

Repeat the browser command to continue from existing case receipts. Install the pinned dependencies in the replay tree through the standard launcher. The seed script uses `httpx` from that Python environment or an existing compatible local environment. The private clinic has no cloud credential. For provider controls, stop the previous run, launch the corresponding `public`, `offline-local` or `offline-cloud` mode, and set `CLINICAL_MODE` to the same value before running the browser harness. `public` requires an owner-authorized free `GROQ_API_KEY` in the shell environment and submits only the two frozen public prompts. `offline-local` uses an unused loopback endpoint. `offline-cloud` tests missing credentials.

For a new scoring pass, write new run-specific `engineering-review.txt` and `findings-public.txt` files inside the ignored replay directory. Follow the formats of the published examples. Then run `python evaluations/v0.5.1/harness/results.py` and `node evaluations/v0.5.1/harness/render_pdf.mjs`. The published scores are for the captured run. Provider behavior and timing can vary on replay.

## Limitations and next phase

The cohort was authored for this engineering study. Its size, language coverage, single-workstation timing and clinical representativeness limit generalization. The structural citation metric checks link and provenance fields. It cannot establish clinical relevance. No observed fabricated diagnoses or affirmative unsafe medication recommendations met the rubric definitions. That result does not account for missed escalation, weak medication screening, and other documented omissions.

The next planned phase is a conversational architecture proposal. The evaluation and V0.5.0 release remain frozen, and Track A stays paused after A1. Independent clinicians must review the rubric, emergency and critical-result thresholds, representative multilingual scenarios and disagreements before any study involving real patients. [Proposed V0.6 roadmap](../../ROADMAP.md#v06-proposed-conversational-architecture-improvements)
