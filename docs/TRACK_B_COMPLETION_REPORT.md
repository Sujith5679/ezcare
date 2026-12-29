# V0.4.1 Track B completion report

The work builds on `98d1543` in EzCare Simple. It retains React, FastAPI, SQLite, LangGraph, the Windows launcher, the approved local evidence bundle, Groq and the existing Ollama tag. Work was limited to the local, fictional-data research environment.

| Status | Scope |
| --- | --- |
| Complete and verified | Generic-MIME and phone-sized image uploads, specific invalid-document diagnostics, original retention and review, local plan schema and role rejection, tested Tamil emergency phrases, seeded local-only patient and doctor accounts, connected booking and doctor report access in Edge, a live authorized report explanation and sourced live public lookup. |
| Implemented but insufficiently evaluated | Flexible multilingual planning, multi-intent handling, private medical and clinician-draft explanations, name and hours discovery, Tamil navigation, mixed-language evidence rewriting, evidence-conditioned response depth, alternate scan scale, and optional Ollama weight residency. The frozen nine-prompt intent suite and the procedural OCR fixtures are engineering checks only. |
| Dependent on future medical datasets or model development | Broader brand aliases, clinically reviewed interaction evidence, claim-level entailment and contradictions beyond the locked cases, comprehensive OCR and knowledge coverage for Tamil and Hindi. Tamil OCR also requires compatible installed language assets. |
| Dependent on clinical validation | Triage, diagnosis and treatment safety, model clinical accuracy, clinical translation review, longitudinal escalation criteria and professional credential verification. Clinician draft approval and privacy boundaries stay in force. |
| Dependent on hardware | Representative handwriting and general clinical vision verification require datasets and workload testing. The synthetic vision probe covers only basic model compatibility. |
| Deferred voice or deployment functionality | STT, microphone capture, TTS, public deployment, verified external appointments and remote MCP integration. Responses are delivered as a whole after validation. Token streaming would need a separate design for validated partial output. |

## Measured baseline

At `98d1543`, 30 backend tests, six frontend tests and the Vite build passed. At Track B close, 38 backend tests, six frontend tests and the build passed. The final live intent run scored 9/9 against 5/9 for the deterministic rules. Printed OCR improved from 28/30 to 29/30 exact rows, and the three-page scan improved from 7/9 to 8/9. Retrieval precision@3 stayed at 0.4667 and recall@3 at 0.80, with all 23 evidence citations passing integrity checks. Live map searches returned 12 listings each for Chennai and Delhi. These are engineering results using a small set of fixtures and public searches.

The current Groq service rejected access. Eligible general chat used the observed local fallback. The installed MedGemma model also generated routine medical education and an authorized report explanation during live checks.

## Operator setup

With `EZCARE_LOCAL_DEVELOPMENT=1`, `.\.venv\Scripts\python.exe -m scripts.seed_track_b` creates `patient1@ezcare.test` and `doctor1@ezcare.test` once. It saves generated passwords in the ignored `data/track-b-credentials.json` file. For the first initialization, add `--prompt-passwords` to supply your own passwords. The script preserves existing users and records. The doctor profile is marked fictional and unverified. The accounts use the usual sign-in page and are accepted only from loopback when local development is enabled.

See the [verification record](CONVERSATIONAL_E2E_TEST_REPORT.md), [intent evaluation](INTENT_ROUTING_EVALUATION.md), [model comparison](MODEL_COMPARISON.md), [integration review](API_MCP_INTEGRATIONS.md) and [guardrails](GUARDRAILS.md).
