# EzCare Simple roadmap

## V0.6 proposed conversational architecture improvements

The V0.6 assessment traced frozen V0.5.1 outcomes to routing, inference and response-release decisions. P0 implements warning-sign assessment, laboratory safety guidance and privacy checks. P1 adds on-device semantic routing and contextual questions. P2 refines those questions, source support, report interpretation and CPU admission in the same standalone backend. The held-out evaluation and independent clinician review await owner approval. [P0 implementation](docs/v0.6/P0_SAFETY_AND_PRIVACY.md) · [P1 evaluation](evaluations/v0.6/p1-conversation/README.md) · [P2 implementation](docs/v0.6/P2_CLINICAL_REASONING_AND_EVIDENCE.md) · [P2 evaluation](evaluations/v0.6/p2-reasoning/README.md) · [Implementation plan](docs/v0.6/IMPLEMENTATION_PLAN.md)

P2.1 isolates clinical reasoning in native MedGemma, through the Gateway, and in the full app. It addresses recoverable losses in episode state, question handling and evidence matching. [P2.1 reasoning diagnostics](docs/v0.6/P2_1_REASONING_DIAGNOSTICS.md) · [P2.1 evaluation and decision gate](evaluations/v0.6/p2.1-diagnostics/README.md)

P3 prepares V0.6.4 for a local research freeze. It adds grounded medication questions, expands question equivalence, profiles CPU inference and exercises production browser, privacy and recovery journeys. Review the remaining clinical reasoning, dependency and performance limits before an owner decision on P4 and any held-out evaluation. [P3 implementation](docs/v0.6/P3_INTEGRATION_AND_HARDENING.md) · [P3 results and verification](evaluations/v0.6/p3-integration/README.md)

1. Evaluate emergency and high-risk lab signals before scope routing, retrieval or generation. Review India-specific escalation language, patient and caregiver paraphrases, spelling variation, and safe behavior when inference is unavailable.
2. Maintain structured symptom and consented record context across short answers, corrections and topic changes. Ask focused questions about onset, severity, warning signs, exposures and medication risks before offering a differential. Keep clinical permissions and approval in the backend.
3. Retrieve evidence only when relevant and attach citations to the claims they support. Prefer explicit uncertainty when facts or sources are insufficient. Check deterministic reading guidance against the value, unit and supplied context.
4. Use the current cases as frozen regression evidence. Reserve the separate 50-case bank for independent V0.6 review and use a different set for development. The [implementation plan](docs/v0.6/IMPLEMENTATION_PLAN.md#proposed-engineering-exit-gates) defines proposed engineering gates.

Track A remains paused after A1. The V0.5.0 release and V0.5.1 evaluation remain available for comparison.

## Documentation and evaluation convention

For subsequent versions, put publishable architecture documentation under `docs/<version>/` and audited evaluation packages under `evaluations/<version>/`. Keep private records, raw experimental captures, unreleased evaluation sets and runtime artifacts under the ignored `data/` directory.

## V0.5.1 refinement for owner review

The candidate combines chat relevance, authorized memory, locality search and report review with document, privacy and Gateway hardening. Owner review uses the local release readiness report. Representative document and clinical validation, production identity controls and dependency review remain future gates. The V0.5.0 baseline remains the published release. [Refinement report](docs/V051_REFINEMENT_REPORT.md) · [Hardening verification](docs/V051_RELEASE_READINESS.md)

## V0.5.0 Track B freeze

Track B closes with the standalone, loopback-only fictional-data research PoC at `v0.5.0`. The release retains chat, consented records, internal appointments, clinician-reviewed drafts, reference retrieval, OCR and local voice. Independent clinical validation, production identity controls, handwriting and speech evaluation, and external care integrations remain future gates. [Final closeout and recovery](docs/TRACK_B_FINAL_CLOSEOUT.md)

## Track A paused after A1

The A1 audit and feasibility report are complete. The owner can resume at section 4, step 1 after authorizing the independent synthetic mechanics experiment. Confirm no-charge resources and private checkpoint storage, then pin the selected model, stack, seed and frozen synthetic split. The first trial is text-only. There are zero medical records approved for training. [Resumption preflight](docs/TRACK_A_A1_FEASIBILITY.md#4-proposed-qlora-mechanics-experiment) · [Dataset eligibility](docs/TRACK_A_A1_DATASET_AUDIT.md)

## V0.4.2 historical gates

At V0.4.2 the live Groq run was credential-blocked. Other open gates included physical microphone evaluation, speech assets, representative scans and handwriting, and clinical and evidence review. See the current V0.5.0 closeout for the verified replacement credential and later results. [V0.4.2 report](docs/V042_IMPLEMENTATION_REPORT.md)

## V0.4.1 Track B follow-through

The browser-tested fictional journey and tool boundaries are recorded in the [Track B report](docs/TRACK_B_COMPLETION_REPORT.md). Next gates include a broader frozen multilingual intent set, clinical and translation evaluation, confirmable external service access, and device checks for voice. Restore the authorized Groq credential before rechecking the online route.

## V0.4 conversational workspace

The local chat-first workspace covers in-app scheduling, consented records, symptom intake, clinical review and operator tools. The [tool matrix](docs/TOOL_REGISTRY.md) identifies supported actions and verification. Next validation work covers broader intent and multilingual paraphrases, representative handwritten and multi-page reports, operator-managed MedGemma, and independent clinical and accessibility review.

## V0.3 local PoC

- The standalone Windows launcher uses Simple's own database and approved asset bundle. The archived benchmarks and reference repositories remain available as historical sources.
- The local care flow covers guest report review and transfer, doctor registration and evidence review, consented consultation, internal booking, draft revision and approval, acknowledgement and follow-up outcomes.
- The admin workspace provides account, credential, system and operational activity views with loopback access. Consent is enforced on patient and clinical record reads.
- The [completion checklist](docs/PRODUCT_COMPLETION_CHECKLIST.md) and [end-to-end test report](docs/END_TO_END_TEST_REPORT.md) show the current results. [Gap analysis](GAP_ANALYSIS.md) tracks remaining scope.

## Deferred product and verification work

| Priority | Area | Acceptance evidence |
| --- | --- | --- |
| PoC follow-through | Hindi and accessibility | Exercise key journeys using keyboard and screen reader. Review currently English form feedback and Hindi health wording with readers. |
| PoC follow-through | Monitoring and intake | Verify recurring tasks and report-informed questions with fictional records, explicit scopes, missed-event recovery and simulated worsening. |
| PoC reliability | OCR and failure handling | Extend locked fixture coverage to representative scans and bilingual fields. Compare literal failure modes while keeping correction available. Exercise interruption, cancellation and prolonged outages. |
| Evidence gate | Grounding and medical knowledge | Use reviewed source and claim labels, varied language, contradictions and appropriate abstention on a frozen suite. Inspect rights and provenance before any new dataset activation. |
| Optional local inference | Operator-managed Ollama | Exercise the local provider, native versus reduced tool paths and privacy with a versioned operator-managed model. |
| Future release | Identity and clinical safety | Apply constitutional clinician/admin MFA, governance, privacy and security requirements. Validate clinical safety independently before considering patient use or accuracy claims. |
| Future release | Model research and training | Follow the separate rights, privacy, hardware and evaluation gates in the [model plan](MODEL_TRAINING_PLAN.md). |
