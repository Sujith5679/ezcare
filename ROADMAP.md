# EzCare Simple roadmap

## V0.5 Track B owner review

The local fictional-data PoC is at the application freeze review. The [Track B final closeout](docs/TRACK_B_FINAL_CLOSEOUT.md) records the final measurements, verification commands and open boundaries. Clinical validation, release identity controls, real-world handwriting and speech evaluation, external appointment services and model research each require a separate owner decision.

## V0.4.2 historical gates

The seven implementation phases and measured coverage are recorded in the [V0.4.2 report](docs/V042_IMPLEMENTATION_REPORT.md). Remaining gates include a working authorized Groq credential, speech assets and physical microphone evaluation, more varied scanned and handwritten reports, broader medical evidence evaluation and independent clinical and safety review. External appointment availability and MCP require a named, authorized integration.

## V0.4.1 Track B follow-through

The browser-tested fictional journey and tool boundaries are recorded in the [Track B report](docs/TRACK_B_COMPLETION_REPORT.md). Next gates include a broader frozen multilingual intent set, clinical and translation evaluation, confirmable external service access, and device checks for voice. Restore the authorized Groq credential before rechecking the online route.

## V0.4 conversational workspace

The local chat-first workspace covers in-app scheduling, consented records, symptom intake, clinical review and operator tools. The [tool matrix](docs/TOOL_REGISTRY.md) identifies supported actions and verification. Next validation work covers broader intent and multilingual paraphrases, representative handwritten and multi-page reports, operator-managed MedGemma, and independent clinical and accessibility review.

## V0.3 local PoC

- The standalone Windows launcher uses Simple's own database and approved asset bundle. The archived benchmarks and reference repositories remain available as historical sources.
- The local care flow covers guest report review and transfer, doctor registration and evidence review, consented consultation, internal booking, draft revision and approval, acknowledgement and follow-up outcomes.
- The admin workspace provides account, credential, system and operational activity views with loopback access. Consent is enforced on patient and clinical record reads.
- The [completion checklist](docs/PRODUCT_COMPLETION_CHECKLIST.md) and [end-to-end test report](docs/END_TO_END_TEST_REPORT.md) show the current results. [Gap analysis](GAP_ANALYSIS.md) tracks remaining scope.

## Remaining product and verification work

| Priority | Area | Acceptance evidence |
| --- | --- | --- |
| PoC follow-through | Hindi and accessibility | Exercise key journeys using keyboard and screen reader. Review currently English form feedback and Hindi health wording with readers. |
| PoC follow-through | Monitoring and intake | Verify recurring tasks and report-informed questions with fictional records, explicit scopes, missed-event recovery and simulated worsening. |
| PoC reliability | OCR and failure handling | Extend locked fixture coverage to representative scans and bilingual fields. Compare literal failure modes while keeping correction available. Exercise interruption, cancellation and prolonged outages. |
| Evidence gate | Grounding and medical knowledge | Use reviewed source and claim labels, varied language, contradictions and appropriate abstention on a frozen suite. Inspect rights and provenance before any new dataset activation. |
| Optional local inference | Operator-managed Ollama | Exercise the local provider, native versus reduced tool paths and privacy with a versioned operator-managed model. |
| Future release | Identity and clinical safety | Apply constitutional clinician/admin MFA, governance, privacy and security requirements. Validate clinical safety independently before considering patient use or accuracy claims. |
| Future release | Model research and training | Follow the separate rights, privacy, hardware and evaluation gates in the [model plan](MODEL_TRAINING_PLAN.md). |
