# V0.4.1 guardrails

| Boundary | Enforced application behaviour |
| --- | --- |
| Input and emergencies | Body, document, page, bitmap, time and output limits. The app evaluates definite emergency patterns before inference and preserves immediate English, Hindi and Tamil guidance for supported phrases. |
| Planning | Local model output must satisfy the plan schema. Workflow names are allowlisted by role. Identifiers, arbitrary URLs, executable instructions and write arguments cannot be supplied by the proposal. Follow-up context remains conversation-owned. |
| Profile and reports | Ownership and current grants are checked at read time and after a generated report explanation. A named family relationship prompts a profile choice instead of assuming the patient’s own record is the relative’s. Originals and manual corrections remain available to authorized users. |
| Tools and writes | Application handlers validate input and typed output. Writes require a session-bound confirmation, with authorization and consent checked at execution. Durable receipts protect against duplicate confirmations. Provider and lookup failures do not report success. |
| Models and grounding | Private readings, documents and authorized charts stay on loopback. Sources and report text are data. Local numeric and unit checks reject new values or incompatible units, and generated summaries remain clinician-only drafts until the exact revision is approved. |
| Public information | Provider endpoints and links are constrained. Names, hours, addresses and fees carry source provenance. Cached and live source states are distinct. External availability is unknown unless an authorized provider establishes it. |
| Online preference | Accounts and guest sessions default to automatic routing for eligible requests. The server stores optional local-only settings and rechecks them before egress. Private conversations and on-device history stay local. Europe PMC receives controlled public terms, dates and publication filters. |
| Progress and replay | Fixed activities can stream before the validated message. Regeneration accepts the last matching persisted user prompt for a supported response type. It excludes the old answer from the new context and cannot replay confirmations. |
| Vision and voice | Photo agreement is literal and read-only. The original and report scope are checked before and after inference. Dictation requires on-device browser recognition. Playback uses a local voice and plain text. |

The checks are defence in depth for a fictional-data PoC. The model validators do not prove entailment, clinical accuracy, complete prompt-injection coverage, or medical translation quality. Clinical use requires independent evaluation and the applicable constitutional release gates.
