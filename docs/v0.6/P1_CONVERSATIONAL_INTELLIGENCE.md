# EzCare V0.6.1 P1 conversational intelligence

P1 uses a local MedGemma proposal to understand patient language and select one useful next question. The existing P0 assessment still handles emergencies and critical lab findings before ordinary clinical generation. FastAPI owns access, LangGraph coordinates the clinical turn, SQLite stores bounded conversation state, and EzCare Gateway enforces model and output policy. Eligible public agentic requests retain the existing route. [P0 policy](P0_SAFETY_AND_PRIVACY.md) · [P1 engineering evaluation](../../evaluations/v0.6/p1-conversation/README.md)

~~~mermaid
flowchart TD
  U[Message and session] --> S[P0 current warning-sign check]
  S -->|Immediate| X[Deterministic guidance]
  S -->|Continue| R[Resolve authorized episode and pending question]
  R -->|Affirmed P0 warning| X
  R -->|Existing workspace function or report| W[Backend-owned handler]
  R -->|Clinical or unresolved| M[Local Gateway schema proposal]
  M --> V[Verify literal spans and subject]
  V --> C{Question, records or evidence}
  C -->|Record request| W
  C -->|Question or cautious uncertainty| F[Release check]
  C -->|Tentative supported topic| E[Local claim and excerpt check]
  E --> F
  W --> F
~~~

## Intent and state

The ordinary clinical path uses the private `clinical_conversation` Gateway task. The schema proposes clinical, medicine, history, report, education, clearly unrelated, or unclear intent. P1 feeds new or awkward symptom language to that task even when legacy keyword routing does not recognize it. Explicit workspace commands, selected reports, deterministic reading safety, public education and the existing emergency route continue through their owning handlers. A local outage or malformed proposal produces conservative clarification or an existing deterministic fallback. The application gives semantic results no authority to authorize records, select a profile, dispatch tools or perform clinical writes. [Semantic turn](../../backend/agents/clinical_conversation.py) · [Chat integration](../../backend/api/chat.py)

An episode has a server-selected subject, optional authorized profile, revision, update time, bounded observations and up to five pending or answered questions. Observation dimensions include symptoms, onset, duration, severity, progression, associated signs, history, medication, allergies, measurements, reports, location and exposures. Each accepted patient observation carries an exact span from the current turn, dimension, status and source turn. Short answers can resolve a pending question and carry both turn references. A bare affirmation of a warning question is treated as an inference from the question and answer, then checked by P0 outside the model path. Corrections mark earlier observations contradicted. Unknown and negative observations preserve uncertainty instead of filling in facts. Reports retain their existing source page and review state, and authorized report context may include exact reviewed fields for an explicitly referenced report.

The API checks conversation ownership and profile access before loading the episode. An explicit subject or profile switch drops the earlier episode from the model prompt. Authorization is checked again at provider dispatch and before release. Separate authorized record lookups handle chart summaries, report comparisons and medication prompts. The app retains limited record-category references in episode metadata, and the record system remains authoritative. Private prompt text and rendered private replies continue to use neutral history markers. The episode bounds and expiry prevent a conversation from acting as a durable chart. Ambiguous identity or unavailable consent blocks chart context and may require clarification. [Episode schema and reconciliation](../../backend/agents/clinical_state.py) · [Record access](../../backend/services/record_access.py)

## Follow-up and release

MedGemma can return one focused question and a candidate evidence topic in the same bounded invocation as the intent and observation spans. The backend removes duplicate or already-answered question dimensions and rejects treatment instructions, links and ungrounded diagnosis language. A candidate condition can appear only as a qualified possibility after the existing local retrieval path finds a relevant excerpt supporting part of the observed presentation. Contradictory or insufficient evidence produces uncertainty or a focused question. This is a conservative lexical relevance check and has no clinically validated support threshold.

Plain symptom clarification uses no retrieval by default. Explicit record requests and clinical actions stay in the backend, and clinically significant lab results retain the deterministic P0 guidance. P1 introduces no extra service, cloud fallback for private requests, automatic treatment or change to clinician approval. It uses the pinned Gateway distribution and its cancellation, admission, rate and token limits. Timing and scope metrics distinguish model attempts from displayed text.

## Remaining gates

The evaluator compares fixed published V0.5.1 patient turns for all 75 cases against P1. Those patient turns may not answer the questions P1 chose. Separate engineering cases exercise the new dialogue behavior. Corrected-state retention and evidence relevance are measured engineering proxies. Independent clinician rubrics and broader multilingual, caregiver, contradictory-record and ambiguous-risk review are still required. The 50 reserved cases remain outside this work. Final evaluation and release review await owner approval.
