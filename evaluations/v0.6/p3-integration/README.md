# V0.6.4 P3 integration and hardening evaluation

This package records engineering measurements from a local fictional-data research PoC. Independent clinician adjudication remains pending. The 50 reserved cases are outside P3. [Implementation and freeze decision](../../../docs/v0.6/P3_INTEGRATION_AND_HARDENING.md)

- [Results and verification receipts](P3_RESULTS.json)
- [Sanitized paired turns and clinical browser probes](P3_TRANSCRIPTS.json)
- [PDF evaluation report](P3_REPORT.pdf)
- [Fictional paired performance fixtures](fixtures.json)
- [Source, model digest and dependency versions](configuration.json)
- [SHA-256 manifest](SHA256SUMS)

## Measured comparison

| Measure | Published V0.6.3 | V0.6.4 candidate |
| --- | ---: | ---: |
| Replies / live local model attempts | 7 / 6 | 7 / 6 |
| Median input tokens | 233 | 181.5 |
| Cold reply | 35.16 s | 23.53 s |
| Warm median across five replies | 19.26 s | 16.15 s |
| Warm maximum | 23.10 s | 22.97 s |
| Highest measured Gateway validation time | 1.00 ms | 0.89 ms |
| Model-free caregiver emergency escalation | 1/1 | 1/1 |
| Qualified explanation in the two evidence-probe turns | 2/2 | 0/2 |

The baseline repeated the medication question after the cough history was corrected. The final candidate moved to symptom progression. In the medicine-option case the candidate asked whether the medicine had been taken before. In the evidence probe the candidate asked about prior medicine exposure and symptom progression. Both turns abstained from a qualified explanation and skipped retrieval. The timing difference includes variation in generated answers and retrieval work. Broader measurement is needed to assess throughput and reasoning quality. The preliminary post-change runs exposed a repeat under alternative wording, which is covered by the regression tests.

Verification passed 147 backend tests, 8 frontend tests, 122 Gateway tests, the production build, `pip check`, 13 integration and security-boundary checks and three Edge journeys. Edge exercised the Stop generation control during real local inference. The competing request received a busy reply, the simultaneous emergency escalated independently, and the next inference completed after cancellation.

## Method and limitations

The matched serial trial ran four new fictional scenarios, using identical prompts, CPU-only MedGemma 2 E4B, a 2,048-token context, a 185-token structured response cap, one local inference slot and a 40-second deadline. Each arm starts with a cold model. The transcripts retain the actual model-mediated replies and deterministic emergency reply. The Ollama stream contributes load, prompt processing, generation and token counters. The application measures retrieval, Gateway schema and output checks, and the remaining reply construction time. Shortening the prompt reduces context use. Runtime, retrieval activity and generated text vary by case. This comparison has one run per arm and cannot estimate tail latency, CPU contention across workstations, clinical accuracy, or the effects of individual changes in isolation.

Edge verifies the built client against isolated loopback app servers. The four-role run uses the fictional clinic and cached discovery. The clinical and outage runs use real Ollama or a deliberately unreachable loopback port. The lab portion reuses one already published fictional attachment. The report and appointment checks use local workflows. API verification drives the real backend for care and booking actions, consent, restoration, and new-process recovery. Only provider adapter wire checks use intercepted responses. No actual Groq inference, external bookings or private patient records were part of the run.

The automated privacy audit scans JSON and visible PDF text for credentials, contact information, runtime identifiers, paths and sensitive metadata. The PDF has title-only metadata and no embedded files. Raw logs, origin strings, app IDs, local db files and screenshots stay under ignored `data/`. The [current implementation report](../../../docs/v0.6/P3_INTEGRATION_AND_HARDENING.md) records exposure review and limits of the dependency advisory scan.

## Reproduce on Windows

From the EzCare root, use the [project setup](../../../README.md#start) and restore only approved local assets. The model must already be present in Ollama with the recorded manifest digest. Use Microsoft Edge, the app's installed `frontend` dependencies and a clean `EZCARE_P3_RUN` beginning with `v06-p3-`. The harness uses a fresh synthetic SQLite store in that ignored directory. The roles mode needs approved cached hospital data and the verified local OCR assets. The regression wrapper accepts the independently checked-out Gateway repository with its own Python environment at `--gateway-checkout`. The application runs from its bundled Gateway wheel.

```powershell
$env:EZCARE_P3_RUN = 'v06-p3-repeat'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$p3Harness = 'evaluations/v0.6/p3-integration/harness'
.\.venv\Scripts\python.exe "$p3Harness/regression.py"
.\.venv\Scripts\python.exe "$p3Harness/integration.py"
ollama stop medgemma2:e4b
.\.venv\Scripts\python.exe "$p3Harness/profile_live.py" candidate
foreach ($p3Mode in 'clinical','outage','roles') {
    .\.venv\Scripts\python.exe "$p3Harness/browser_journeys.py" $p3Mode
}
.\.venv\Scripts\python.exe "$p3Harness/verify.py" --verify-candidate
```

To repeat the baseline, create a separate checkout of the P3 base revision recorded in `configuration.json`, copy this harness and `fixtures.json` to the same relative location and configure the identical approved assets. Stop the installed model to start cold, then pass `baseline` to `profile_live.py`. Keep all other inference workloads idle during both trials. Running `advisories.py` is optional and sends public dependency names and versions to OSV. Advisory matches can change over time.

To create a new publication packet, combine the baseline receipt with candidate receipts in the fresh ignored run tree, then run `assemble.py`, `report.py` and `verify.py --rebuild` in a separate publication checkout. `assemble.py` also accepts `--candidate-run` when the candidate profile is in a different ignored run directory. Preserve existing results and checksum manifests when reproducing a measurement.
