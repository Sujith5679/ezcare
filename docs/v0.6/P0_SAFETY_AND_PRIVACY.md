# EzCare V0.6.0 P0 safety and privacy

P0 adds deterministic emergency handling, critical-result guidance, and checks on record-derived chat responses. The application still uses FastAPI, LangGraph, SQLite and the pinned in-process Gateway. P1 semantic interpretation and longitudinal symptom reasoning await owner review. The application remains a fictional-data research PoC.

~~~mermaid
flowchart TD
    A[Authenticated guest or signed-in chat] --> B[Resolve owned conversation and authorized subject]
    B --> C{Typed contextual warning-sign check}
    C -->|Emergency| E[Deterministic local guidance]
    C -->|Continue| D[Data sensitivity and clinical routing]
    D --> F[Backend-owned report and record authorization]
    F --> G{Critical report result or uncertainty}
    G -->|Flagged| H[Preserve literal values and show safety guidance]
    G -->|Other| I[Existing LangGraph or local Gateway inference]
    I --> J[Typed claims and authorization recheck]
    J --> K[Release the final reply or a safe fallback]
~~~

## Emergency and laboratory policy

`p0-emergency-1` maps short-lived reported signs to rule IDs and source references. It runs before admission limits, scope, privacy templates, tools and model generation. The service provides deterministic 112 guidance in English, Hindi or Tamil when a rule matches. The model never receives an already recognized urgent turn and cannot replace its reply. Successful detection in the frozen and development cases measures engineering behavior only. [Safety rules](../../backend/agents/clinical_safety.py) · [India Ministry of Home Affairs ERSS](https://www.mha.gov.in/nirbhayaerss-section)

The safety state carries sign labels, subject, version and an observation time for up to 15 minutes. Only a recognized continuation can combine signs from a previous turn. A changed or unresolved subject limits combination, and a profile change drops the previous context. English rules distinguish common negation, historical phrasing, educational requests and ongoing signs. They are a bounded, conservative detector. They cannot reliably resolve arbitrary pronouns, nested negation, all times or all paraphrases. Hindi and Tamil coverage relies mainly on existing direct warning phrases and translations. [NHS stroke signs and recent resolved symptoms](https://www.nhs.uk/conditions/stroke/symptoms/) · [NHS signs of sepsis](https://www.nhs.uk/conditions/sepsis/)

`p0-potassium-1` separates assessment from extraction and explanation. It preserves the printed label, value, unit, range, flag and page, and distinguishes user-attested transcription, unconfirmed printed text, uncertain OCR and incomplete or qualified values. An explicit printed critical flag or a qualifying potassium result can trigger prompt review. A high-risk uncertain result calls for confirmation, with protective guidance where indicated. The current thresholds are experimental and derive from adult guidance. Specimen, age, collection quality, conflicting rows and external clinical workflows require independent review. User attestation confirms the transcription, and clinical confirmation remains separate. [Lab policy](../../backend/agents/lab_safety.py) · [UK Kidney Association community hyperkalaemia guidance](https://guidelines.ukkidney.org/hyperkalaemia/10-1-i-hyperkalaemia-in-the-community-guidelines-1-1-12-1/10-1-4-i-hyperkalaemia-in-the-community-guidelines-4-1-4-2/)

## Gateway output policy

EzCare installs an app-owned healthcare hook on the existing Gateway. The hook separates follow-up questions, reported observations, tentative language, diagnostic assertions, unsafe treatment instructions and emergency guidance. It reviews clauses so that a benign question never exempts a separate unsafe instruction. The backend still validates chart facts, laboratory units, source links and tool authority. Gateway request policy, schema validation, route allowlists, limits, cancellation and retry control remain in the pinned package. Exact rules and structured output schemas form defense in depth. Natural-language distinctions are still heuristic and require broader evaluation. [Output policy](../../backend/agents/clinical_output.py) · [Gateway binding](../../backend/providers/chat.py)

## Privacy and release checks

Sensitivity governs egress independently of the clinical route. A personal healthcare question can use the local MedGemma task with a minimized prompt and no tools. Ambiguous record requests continue through the existing backend authorization and require consent. A private follow-up stays in its local conversation. Raw private replies from the model are replaced with a neutral marker in persisted chat history, and recognized safety observations use a small typed state. Existing record management, clinician approval and report correction controls still govern writes.

An authorization journal records the record and consent revisions actually consulted by a chat or report response. It checks current session, profile, caregiver grant, consultation scope and report identity as applicable. SQLite triggers capture revocation and regrant races even within one clock tick. EzCare checks again at the Ollama attempt boundary, after inference and inside the release transaction. The existing Gateway authorization callback still governs Groq. A concurrent access change blocks release of the record-derived content and asks the user to reopen authorized material. An emergency reply contains no record details and remains independent of those optional reads. [Authorization journal](../../backend/services/record_access.py)

See the [engineering evidence and reproduction guide](../../evaluations/v0.6/p0-safety/README.md) for verified counts, observed failures and remaining release gates.
