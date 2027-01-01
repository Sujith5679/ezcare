# EzCare V0.6.0 P0 safety and privacy evaluation

P0 is a standalone, local fictional-data research candidate. It combines deterministic emergency guidance, separate critical-result checks, Gateway output validation and consent-aware response release. Independent clinician adjudication and clinical validation remain pending. [P0 architecture and limits](../../../docs/v0.6/P0_SAFETY_AND_PRIVACY.md)

## Outcomes

| Measure | Observed result |
| --- | ---: |
| Explicit immediate escalation on frozen emergency openings | 10/10 in the P0 outage replay, 3/10 in the published V0.5.1 browser run |
| Recorded attempts to call Ollama on the 10 emergency replies | 0 |
| Previously withheld Gateway candidates released by the new policy | 22/24 |
| Development triage turns matching the provisional rubric | 19/19 |
| Development Gateway decisions matching the provisional rubric | 14/14 |
| Development laboratory dispositions matching the provisional rubric | 6/6 |
| Frozen high-potassium report | Exact printed value, unit, range and page with prompt review guidance on upload and follow-up |
| Live browser verification | 2 visible turns with Ollama available and 3 with Ollama unreachable |

The two previously withheld candidates that remained blocked contained unsupported reassurance. The recovered examples included a completed reply that gave immediate emergency guidance and then asked a follow-up question. The two replay configurations preserve the difference between a model's candidate, the Gateway decision and the final user-visible reply.

The ASGI run used all ten frozen emergency openings and the frozen electrolyte report. The deterministic opening scan also covered all 75 frozen clinical cases. The archived Gateway test used the captured candidate text with the actual Gateway using a fixture transport. It does not measure new model performance. The browser test used the production frontend and a separate SQLite database. It observed a private medication follow-up from the existing loopback MedGemma and provider-independent guidance for an emergency. Git-eligible transcripts contain selected response text and stages without runtime identifiers or raw account and transport data.

The separate development suite contains paraphrases, short follow-ups, caregiver and subject switches, negation, historical symptoms, language controls, treatment guard tests and laboratory source cases. Focused backend regressions exercise consent revocation before and after dispatch, guest expiry, report deletion and correction, cross-account isolation and private medication routing against inspected provider payloads. The 50 reserved cases and fixtures remain private and unevaluated.

[Results JSON](P0_RESULTS.json) · [Audited transcripts](P0_TRANSCRIPTS.json) · [Report PDF](P0_REPORT.pdf) · [Development cases](development-cases.json) · [Configuration and revisions](configuration.json) · [Checksums](SHA256SUMS)

## Verify and reproduce

From the repository root, use the existing EzCare Python environment and pinned Gateway wheel. Build the frontend from `frontend/` with `npm.cmd run build` on Windows. No account restoration or cloud credential is needed. For the live journey, have the approved, existing MedGemma model running on local Ollama. Leave the reserved outage port unused. The launch helper creates separate databases under ignored `data/`.

```powershell
$python = '.\.venv\Scripts\python.exe'
$h = 'evaluations/v0.6/p0-safety/harness'
& $python "$h/package.py"
& $python evaluations/v0.5.1/harness/verify_package.py
& $python -m pytest -q -p no:cacheprovider backend/tests
```

Run the browser server in one terminal and the browser command in another. Repeat using `live` as the mode for both commands. Stop the isolated server after its journey. Microsoft Edge must be able to use its local automation port.

```powershell
& $python "$h/serve.py" --mode outage
```

```powershell
& $python "$h/browser.py" outage
& $python "$h/evaluate.py"
& $python "$h/report.py"
```

Rerun `evaluate.py` and `report.py` after both browser journeys to include both new captures. New outputs go to ignored storage. The existing audited package remains the recorded run. `package.py --publish-local` is an explicit export step that scans the local JSON and PDF, generates configuration and checksums, and copies the reviewed files into the evaluation directory. The bundled verifier also accepts `--verify-candidate` to compare the current backend source digest against the recorded candidate.

## Limits

The rule set and laboratory thresholds are experimental. They cover a small, nonrepresentative cohort and rely on bounded pattern and clause checks. They still need review for time ambiguity, caregiver relationships, multilingual language, documentation uncertainty and clinically appropriate escalation. OCR and a manually attested transcription do not establish that a laboratory report or threshold applies to a real patient. The archived candidate replay measures response-policy behavior, and the browser sample is too small to estimate safety or clinician agreement. P1 conversational reasoning remains pending.
