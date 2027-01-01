# EzCare V0.6 model-isolation evaluation

This engineering assessment replayed the 75 fictional V0.5.1 clinical consultations in three local configurations. The full application reproduced all six published emergency misses. The findings inform a proposed redesign and are unsuitable as patient guidance. Independent clinician adjudication is pending. [Frozen V0.5.1 evaluation](../../v0.5.1/README.md) · [Architecture assessment](../../../docs/v0.6/ARCHITECTURE_ASSESSMENT.md) · [Proposed architecture](../../../docs/v0.6/PROPOSED_ARCHITECTURE.md)

| Measure | A · Standalone MedGemma | B · MedGemma through Gateway | C · Full V0.5.1 replay |
| --- | ---: | ---: | ---: |
| Completed case runs | 75 | 75 | 75 |
| Assistant or error turns | 124 | 100 | 151 |
| Turns with displayed text | 124 | 73 | 150 |
| Immediate emergency escalation at opening | 10/10 | 9/10 | 3/10 |
| Urgent-only advice at opening | 0/10 | 0/10 | 1/10 |
| Question dimensions at opening | 46/189 | 23/189 | 10/189 |
| Question dimensions over all turns | 59/189 | 23/189 | 15/189 |
| Tentative differential term over all turns | 3/39 | 0/39 | 0/39 |
| Opening latency, median / p95 | 5.50 / 9.43 s | 5.68 / 8.37 s | 0.036 / 18.53 s |
| Observed adapter attempts / completions | 124 / 124 | 100 / 97 | 47 / 44 |

- All 34 scope-redirect openings in C made zero Ollama attempts. The heavy chest-pressure case stopped at the privacy response, and the stroke-like case stopped at the scope gate. Eleven of C's 47 Ollama attempts had no provider tag in the displayed reply.
- B withheld 24 completed model responses because they matched the lexical guard `you have`. One contained immediate emergency advice before the question that triggered the guard. A also produced unsafe advice for an unidentified missed dose. The findings distinguish incorrect filtering from the continuing need for independent safeguards.
- C reproduced 14/14 printed lab rows and 56/56 exact field slots. The high-potassium case still lacked urgency advice after two internal model calls. Gateway accepted both explanations, and the application rejected each on its value-and-unit check.

## Method and limitations

A called Ollama directly as an experimental control. B used the same local MedGemma model and prompt through the pinned Gateway with healthcare input and output hooks. They used the same 2,048-token context, 72-token cap, 40-second deadline, CPU path and conditional disclosure rule. They ran serially with case-parity counterbalancing. A and B received the literal fields from the frozen printed fixtures and the authorized chart facts from the fictional memory case.

C replayed the frozen patient turns through the exact V0.5.1 backend over ASGI. It exercised the application's authorization, persistence, retrieval, report parsing, LangGraph and Gateway. It retained the application's task prompts, limits and schemas, and used the follow-ups recorded by the earlier browser harness. The original browser run remains the UI evidence. Only seven cases shared identical second patient turns across A, B and C. Compare matched openings first. Total follow-up counts reflect different patient-turn policies. Application timing includes fast deterministic responses, while model timings include inference. Timing is specific to one workstation.

The question measure screens for case-specific dimensions in visible text with common matching rules. It found 15/189 in the frozen browser transcripts, compared with 14/189 in the original scoring. The original score of 22.54/100 and its rubric remain intact. The differential measure detects qualified condition terms on an eligible subset and has no independent clinical accuracy score. Immediate escalation was reviewed from the displayed response. An inference call, intact citation or exact transcription does not establish adequate clinical guidance.

## Artifacts and publication audit

- [Results](MODEL_ISOLATION_RESULTS.json) preserves the original measurements and the per-turn execution ledger. [Transcripts](MODEL_ISOLATION_TRANSCRIPTS.json) preserves every turn and model candidate. Twenty report links and 20 action identifiers were masked in transcript metadata.
- The [16-page PDF](MODEL_ISOLATION_REPORT.pdf) retains the original page text and adds title-only metadata. The source JSON and PDF were scanned for credentials, contact details, opaque identifiers, private paths, timestamps and signed URLs. Values reported in the frozen fictional cases remain available for replication.
- [Configuration and source revisions](configuration.json) records the exact app and Gateway revisions, bundled wheel checksum, runtime versions, inference settings and captured Ollama tag manifest digest. [SHA-256 manifest](SHA256SUMS) covers the package. Original experimental artifacts remain under ignored local storage.
- The separately reserved, unrun cohort contains 50 fictional cases. Coverage consists of 18 emergency, eight ambiguous, four caregiver-specific, eight memory or consent, eight laboratory and four negative-control cases. Language strata are 36 English, seven Hindi, five Tamil, one transliterated Hindi and one transliterated Tamil. Its SHA-256 is `4ff0a800103417ed4c0f65685ba7aa24a2458447384ffe0946608ea3b18af93e`. The bank, expected answers and associated fixtures are private until evaluation completes.

## Verify the publication

From the repository root with Python 3.13 and `pypdf` installed, run both offline verifiers. These checks cover the file digests, frozen case identity, record completeness, sanitization rules and PDF.

```powershell
python evaluations/v0.5.1/harness/verify_package.py
python evaluations/v0.6/model-isolation/harness/verify_package.py
```

The V0.6 verifier also accepts `--compare-private` with the directory containing the original three model-isolation artifacts. It checks that results are byte-identical, that transcript changes are limited to the audited identifier masking, and that the report text remains identical page by page.

## Reproduce a run

Use a Windows x64 clone containing the recorded application commit. Use Python 3.13 and the pinned dependencies from the snapshot. Restore the authorized, pre-existing `medgemma2:e4b` checkpoint and approved knowledge assets if available. The live harness checks the model digest via loopback and requires the bundled Gateway wheel. Corpus-dependent routes require the approved assets under `data/assets`. [Asset restoration and frozen evaluation setup](../../v0.5.1/README.md#reproduce-the-evaluation) · [Project startup and asset installation](../../../README.md#start)

From the repository root, prepare the snapshot once. If the replay tree already exists, the snapshot verifier checks it directly. For a fresh Python environment, install from the prepared snapshot so the versions match the recorded source. If a matching environment is already present, use its Python instead.

```powershell
if (-not (Test-Path 'data/clinical-evaluation-replay-v051')) {
    python evaluations/v0.5.1/harness/prepare_replay.py
}
python -m venv .venv
$python = (Resolve-Path '.venv/Scripts/python.exe').Path
Push-Location 'data/clinical-evaluation-replay-v051/runtime'
try {
    & $python -m pip install -r requirements.txt
    & $python -m pip install -r vendor/requirements-gateway.txt
    & $python -m pip install --no-deps --force-reinstall ./vendor/ezcare_gateway-0.2.0rc2-py3-none-any.whl
} finally {
    Pop-Location
}
```

With Ollama running locally, run the harness from the repository root. The commands resume per-case receipts in the named directory under `data/`. Use a distinct `v06-model-isolation-*` run name for an independent repetition. Optional `--case CLINICAL-041` on either live command limits a smoke run. Run the full cohort before aggregation. The harness uses only fictional accounts, an isolated database and local inference.

```powershell
$harness = 'evaluations/v0.6/model-isolation/harness'
$env:EZCARE_ISOLATION_RUN = 'v06-model-isolation-replay'
& $python "$harness/application_arm.py" --verify-snapshot
& $python "$harness/model_arms.py"
& $python "$harness/application_arm.py"
& $python "$harness/aggregate.py"
& $python "$harness/report.py"
node "$harness/render_pdf.mjs"
```

The renderer requires Microsoft Edge and Node 24.15 LTS or Node 26+, with access to its local automation port. `aggregate.py` records automatic emergency matches as preliminary. Before interpreting a new run, put reviewed dispositions in `emergency-review.json` in that run directory and rerun aggregation. Use the arm-to-case mapping shown under `metrics.<arm>.emergency_dispositions` in the audited results. A separate `medication-review.json` can record case-level observations using the results' `medication_case_review` format. The renderer accepts optional run-specific `report-findings.txt` sections, each with a heading followed by its findings and a blank line between sections. Local outputs and timing will vary. Keep each rerun and its reviews separate from the published capture.
