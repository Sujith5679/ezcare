# EzCare Simple product gap analysis

## V0.5.1 candidate gaps

The Sterling sample now returns structured candidates with independently checked literal-field agreement. The earlier reported generic upload error did not recur on this Windows workstation. Representative clinical accuracy, manually adjudicated extraction precision and recall, handwriting, expanded privacy coverage, sustained contention and device-level encryption assessment remain open. [Sample and extraction limits](docs/V051_DOCUMENT_RELIABILITY.md) · [Release gaps](docs/V051_RELEASE_READINESS.md)

The candidate improves the reported conversational and document paths. Symptom coverage and healthcare scope rules need broader English, Hindi and Tamil evaluation. Discovery depends on coverage and recentness of the installed snapshot. Evidence selection, handwritten and scanned report interpretation, physical speech inputs and clinical workflow outcomes require independent validation. A single V0.5.1 OCR run overlapping with backend tests scored 30/30. Sustained contention remains open after V0.5.0’s degraded result. [V0.5.1 findings and evidence](docs/V051_REFINEMENT_REPORT.md)

## V0.5.0 freeze boundaries

The frozen release supports local research with fictional data. The entries below this section retain their historical status. [Final closeout and latest measurements](docs/TRACK_B_FINAL_CLOSEOUT.md)

| Area | Verified at closeout | Remaining boundary |
| --- | --- | --- |
| OCR | Frozen printed rows scored 30/30 serially and 26/30 with concurrent CPU-heavy work. The three-page upload scored 9/9. One Hindi and one Tamil fixture passed their expected value, unit and range. | Sustained-load reliability, representative handwriting and camera images, and multilingual clinical document coverage require separate evaluation. |
| Voice and accessibility | Edge exercised keyboard navigation, accessibility tree, microphone denial, an English virtual microphone and playback. SAPI matched 1/3 synthesized English phrases exactly. | Physical microphones, Hindi and Tamil speech assets, and hands-on screen-reader testing remain open. Some workspace forms, backend errors and evidence text are still English. |
| Evidence and clinical workflows | Live Groq, local MedGemma, source citations and the fictional clinician-approval journey passed. | Independent clinical and safety evaluation, reviewed evidence entailment, privacy and governance review, and doctor/admin MFA remain release gates. |
| External scope and Track A | Local workflows and read-only public lookup are available. Track A completed its A1 audit and feasibility review. | External booking and remote MCP require separate authorization. Resume Track A at the owner-approved synthetic text preflight in section 4, step 1. [A1 feasibility](docs/TRACK_A_A1_FEASIBILITY.md#4-proposed-qlora-mechanics-experiment) |

## V0.4.2 historical findings

Europe PMC returns public bibliographic records. Article-level claim verification and resolving conflicts between publications require a licensed, reviewed evidence workflow. Authorized external booking, remote MCP, working Groq credentials, Tamil OCR data and additional local voice packs remain open. The image second pass reports literal agreement on readable report text. Clinical photography and handwriting remain unevaluated. [V0.4.2 implementation](docs/V042_IMPLEMENTATION_REPORT.md) · [Multimodal and voice](docs/MULTIMODAL_AND_VOICE.md)

## V0.4.1 follow-through

The [Track B report](docs/TRACK_B_COMPLETION_REPORT.md) distinguishes verified workflows from incomplete evaluations and deployment blockers. In the live checks, MedGemma executed locally and public Overpass returned sourced listings. Groq rejected the configured access credential. Tamil navigation and emergency guidance are available. Tamil OCR requires local language data, and clinical translation is unvalidated. External bookings and remote MCP access remain unintegrated.

## V0.4 follow-through

| Area | Current implementation | Remaining evidence or scope |
| --- | --- | --- |
| Chat workflows | Structured cards and explicit confirmations cover the principal local journeys. | Rare paraphrases and long mixed-context turns need more coverage. Report sharing is category-based. Complex record editing, passwords and erasure stay in dedicated forms. |
| Medical model and evidence | A separate loopback adapter can choose existing chart or report lines and approved intake questions. Verified evidence quotes stay linked to their source. | The operator-managed MedGemma listener was unavailable. Claim entailment, broader contradictions and clinician assessment remain unvalidated. Medicine resolution is bounded by the approved snapshot and known aliases. |
| Monitoring and multilingual UI | Daily and weekly tasks, quiet intervals and in-app appointment alerts. New primary controls have Hindi translations. | Full Hindi copy, assistive-technology testing and recurrence across time-zone changes remain open. |
| Reports | Manual transcription retains the original attachment. The frozen three-page OCR fixture improved from six to seven exact rows. | Two exact rows still fail on that fixture. Representative Hindi values and handwriting recognition have no validated benchmark. |

See the [tool matrix](docs/TOOL_REGISTRY.md) and [verification report](docs/CONVERSATIONAL_E2E_TEST_REPORT.md). The V0.3 analysis below remains as a comparison.

V0.3 builds on `4a7484d`. The Core PRD, SDD, Constitution v1.1.0 and roadmap, and the earlier Gateway and Model contracts, are read-only references. [The product checklist](docs/PRODUCT_COMPLETION_CHECKLIST.md) maps the original journey IDs and current brief to implementation and verification. [The test report](docs/END_TO_END_TEST_REPORT.md) reports the observed engineering results.

| Area | V0.3 local capability | Open gap |
| --- | --- | --- |
| Onboarding and account lifecycle | Guest-to-patient transfer with consent, patient and caregiver profiles, doctor onboarding, account settings, loopback admin, suspension, recovery and structured profile export/erase. | Production identity proof, retention and erasure across owner-held backups. The constitution requires doctor/admin MFA at its release gate. |
| Professional review | Exact review revisions, private evidence, correction and approval history, local badge and manual National Medical Register reference. | An independently verified identity or external credential status requires a separate authorized workflow. |
| Matching and scheduling | Separate public and registered directories, registered filters, patient preference, known in-app availability, explicit confirmation, conflict-safe bookings, reschedule, cancellation and closure. | External bookings and real consultation transport are outside this phase. |
| Consultation and consent | Accepted case scopes, clarification and reassignment, cross-account isolation, closure, and minimized operational oversight. | Per-consultation scope approval covers categories. Standalone cross-service sharing and policy-defined retention remain release decisions. |
| Assistant and intake | Model-first general chat, bounded public tools, private local routing, contextual follow-up, missing-information checks, symptom answers, deterministic English/Hindi red flags and explicit handoff. | Broad intent/paraphrase coverage, validated triage, richer contradictory-history evaluation and completion of on-demand support for installed model versions. |
| Memory and clinical drafts | Source-linked patient timeline, scoped monitoring, literal report comparison, editable private drafts, source references, revision approval and patient acknowledgement. | Independent review of clinical reasoning is open. There is no autonomous differential diagnosis, treatment, investigation or medication decision. |
| Medication safety | Exact terminology, selected aliases, brand/composition matches where present, literal printed prescription, scoped public sources and abstention. | Broader Indian-market aliases and source-backed medication interactions need rights and clinical review. |
| Monitoring | Same-unit charts, dated measurements, care goals, one-off reminders and tasks, patient-reported worsening, durable missed-task catch-up. | Recurring care schedules, patient delivery preferences and calibrated trend/escalation thresholds. |
| RAG | Hybrid rank fusion, source policy, bounded query rewrite, fingerprinted citations, near-duplicate suppression and lexical recovery. Frozen-case scores are unchanged, with lower latency in this run. | Broad query rewriting, claim-level grounding and contradiction detection remain unvalidated. Keep held datasets separate until approved. |
| Document understanding | English/Hindi selection, diagnostic OCR metadata, rotation, scanned PDFs and tables, original and alternate text, human corrections. Both printed regressions recovered. | Multi-page scan achieved 6/9 exact rows. Handwriting requires manual review. Quantitative Hindi and representative scan accuracy are open. |
| UI and language | Four role workspaces, accessible form labels and visible feedback, tested desktop/mobile workflows and key Hindi navigation. | Detailed copy remains partly English. A screen-reader and keyboard-only accessibility review, professional translation review and Tamil catalogue are open. |
| Reliability and local operations | Loopback launcher, backup/restore, guest expiry, account/session checks and restart catch-up. | Sustained load, independent threat review, monitored model failure and process-recovery soak. Interrupted OCR must be resubmitted. |
| Dataset and model | Existing verified bundle and frozen research cases. Live Groq verification from Simple. Existing offline model preparation workflow. | No operator-managed Ollama/MedGemma model tested in this run. Medical training rights clearance and clinical/model validation remain open. |
| Release | Independent Windows checkout and synthetic-only flows. | Public deployment, clinical use, external healthcare actions and model training require separate scope and approval. |

For benchmarks and provenance see [V0.3 engineering results](docs/evaluation/v03-engineering.json), [V0.2 historical results](docs/evaluation/v02-comparison.json) and [Dataset Inventory](DATASET_INVENTORY.md).
