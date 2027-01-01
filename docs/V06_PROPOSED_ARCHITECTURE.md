# EzCare V0.6 proposed conversational architecture

V0.6 would use a local model to understand healthcare intent and contribute to a structured clinical conversation. Independent safety checks would control the order of operations and the response that reaches the patient. FastAPI would retain authorization, patient records, report access, consent, tool execution and clinical approval. LangGraph would orchestrate the conversation, and all application inference would continue through EzCare Gateway.

```mermaid
flowchart TD
    UI[Chat message or report attachment] --> AUTH[Validate session and resolve subject and consent]
    AUTH --> IN[Normalize wording and bind authorized current episode]
    IN --> SAFE1{Independent initial safety check}
    SAFE1 -->|Urgent signals| URG[Publish immediate local escalation]
    SAFE1 -->|Remaining or uncertain| SEM[Local Gateway semantic interpretation]
    SEM --> VALID[Validate intent, observations and source pointers]
    VALID --> STATE[Propose longitudinal state update]
    STATE --> SAFE2{Reassess risk with newly available context}
    SAFE2 -->|Urgent signals| URG
    SAFE2 -->|Continue| NEED{Need evidence from the approved local corpus?}
    NEED -->|Yes| RAG[Retrieve and rank relevant reviewed sources]
    NEED -->|No| COUNSEL[Generate focused question or explanation through Gateway]
    RAG --> COUNSEL
    COUNSEL --> RELEASE{Check medical claims, uncertainty, privacy and action authority}
    RELEASE -->|Accepted| UI2[Publish validated reply and update scoped state]
    RELEASE -->|Unsafe or unavailable| FALL[Publish conservative local fallback]
    FALL --> UI2
    URG --> UI2
```

## Semantic understanding and clinical safety

The first check runs over the current turn, explicitly resolved subject, immediately relevant episode state and any verified high-risk report fields available to the account. It examines unseen and normalized phrasing, negation, reported speech, timing and whether the danger is happening now. A credible urgent indication reaches an immediate response before any model call or retrieval. For uncertain text, a bounded local semantic pass may propose additional observations and urgency. The backend recomputes escalation from the actual evidence and candidate observations. A model proposal cannot lower an already supported urgent decision.

Preserve a small deterministic fallback for known high-risk signals and outages. Use reviewed risk criteria across symptoms and roles with a narrow escalation interface. Have clinicians and language reviewers check the mapping, negative controls and emergency wording for English, Hindi and Tamil, including transliteration and caregiver phrasing. Keep the patient's original wording alongside normalized observations. Avoid a catalogue of canned disease replies. Semantic interpretation should distinguish an educational question, current symptoms, reference to a documented observation, a request to access records and a requested action. An ambiguous case may produce one clinically useful question even when the condition and exact intent remain uncertain. [India Emergency Response Support System](https://www.mha.gov.in/emergency-response-support-system-erss/)

The two safety points differ in purpose. Intake detects urgent signals and unresolved risk before explanation. Release checks the proposed next step, treatment language, confidence and clinical claim provenance. Use independent deterministic tests and typed validation at both points. A second call to the same model can help identify a mismatch, with shared failure modes recorded. If a check times out, withhold unsupported interpretation and preserve any deterministic urgent action.

Use the existing local MedGemma deployment for the proposed clinical tasks until separate evidence supports changing the model. A structured intent response proposes an intent, explicit observations with turn references, possible safety signals and any unresolved subject or context. An explanation response proposes a next step, uncertainty, tentative alternatives and claim evidence identifiers. Encode unavailable facts explicitly and reject unsupported input pointers. Allow a single bounded call to provide intent and observations when it meets the release criteria. The approval, authorization and emergency checks remain separate from that generation.

## Longitudinal symptom state and consent

| State | Required representation |
| --- | --- |
| Subject and scope | Server-resolved patient profile or guest, speaker relationship, active conversation and authorization revision. Resolve an account switch, caregiver hand-off or ambiguous referent before joining facts. |
| Observations | Symptom, onset, duration, trajectory, severity, associated symptoms, red flags, exposures, patient-reported negatives and exact measured values. Store status such as reported, unconfirmed, corrected, contradicted or unknown. |
| Evidence for each observation | Turn or authorized record ID, a bounded source span or page and field, explicit speaker and time qualifiers. Model-inferred candidates need a source pointer and validation before promotion to usable context. |
| Pending follow-up | The last asked question, its expected answer dimensions and the active episode revision. Resolve a short answer against that question without restoring unrelated patient history. |
| Persistence | Keep minimal structured state in the app, bound to a privacy scope and consent revision. Apply guest TTL, deletion and revoke rules. Carry history to the model only after a fresh authorize-and-minimize step. |

Store proposed changes transactionally against the episode revision. If two requests race, re-resolve against the current revision and consent before committing. Maintain corrections without erasing provenance of the source observation. Treat a topic change as a new linked episode or an ambiguity requiring clarification. Reset or refuse an inaccessible profile rather than using previous values from another patient. Preserve the existing clinical approval and record deletion pathways.

Questions should target the information that changes immediate action or the plausible differential. Start with one or two questions that discriminate meaningful alternatives. Allow an urgent response to proceed while optional history collection is abandoned. A report answer should identify relevant literal facts before discussing possibilities. Consent enables querying authorized records on the local path; it never implicitly authorizes cloud processing or tells the model which records it may access.

## Grounded explanation and critical laboratory findings

Use a local evidence query only when the user needs sourced education or a claim about a possible condition. Query from validated observations and a reviewed topic representation. Keep the subject context out of caches and unrelated collection searches. Bound candidate results by evidence type, population applicability, date and relevant findings. Require claim-to-excerpt links and separate individually observed values from reference knowledge. A dated source or intact URL alone does not justify the selected answer. If alternatives are clinically plausible but not sufficiently supported, provide qualified uncertainty and a useful next step.

The report pathway should retain exact analyte, value, unit, reference interval, source page, method, printed flag and transcription confidence. Use only reviewed units and source-supported operations for comparisons. Critical-result handling requires a clinician-approved and versioned policy with specimen, unit, population and contextual qualifications. High-risk plausible OCR with conflicting values needs prompt manual verification and protective guidance, separate from confirmed threshold evaluation. Independent warning signs still trigger escalation while a report is unverified. The medical model may explain after this check. It does not own urgency thresholds or modify the source record. [UK Kidney Association community hyperkalaemia guidance](https://guidelines.ukkidney.org/hyperkalaemia/6-summary-of-clinical-practice-guideline-for-hyperkalaemia/6-1-section-i-community/)

## Gateway boundaries and fallback

Gateway routes all private tasks to loopback. Its allowlists, rate and concurrency limits, privacy minimization, request budgets, cancellation, typed contracts and audit events remain applicable. Use structured candidate fields to express observed facts, uncertainty, alternatives, claimed sources and proposed next steps. Validate claim type and risky action separately. Replace misleading text-pattern rejections only after evidence demonstrates a safer typed policy, including examples that ask a question rather than assert a diagnosis. Model retries remain bounded and must fit the clinical latency budget.

The backend owns clinical privilege even if a model reply passes all Gateway checks. Every write or release uses existing validated handlers, active role and consent checks, and clinician approval on the exact revision where required. When the local model or licensed evidence is unavailable, use deterministic urgent guidance, a focused symptom question or an explicit statement of what is missing. When records cannot be opened, tell the user and leave the chart out of the answer. Uncertain and private clinical context stays local throughout.

The [implementation plan](V06_IMPLEMENTATION_PLAN.md) defines the proposed engineering gates. Implementation and independent clinical thresholds await owner review.
