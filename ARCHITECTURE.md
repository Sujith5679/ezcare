# EzCare Simple architecture

## In-process inference Gateway

LangGraph orchestrates conversation and tools. The Gateway provides the only LLM transport boundary and owns provider selection, budgets, admission control, healthcare checks, circuit state and validated replies. The backend still owns patient context, retrieval, OCR, authorized tool execution and clinical release. The launcher installs a versioned wheel from this checkout. [Gateway contract and handover](docs/GATEWAY_INTEGRATION.md)

V0.5.1 hardening checks current authorization before each public model attempt and external lookup. The application classifies sensitive turns and historical context and minimizes local model inputs. Consent, exact report provenance and clinical authorization remain in application services. [Privacy flow and threat model](docs/PRIVACY_AND_THREAT_MODEL.md)

## V0.5.1 conversational refinement

The standalone React, FastAPI, SQLite and LangGraph deployment stays on loopback. The chat route checks emergencies and healthcare scope, selects authorized local memory and uses the existing tool paths for care and clinician approval. Patient-facing evidence adds relevance checks to the existing retrieval stack. Natural locality search uses the installed map snapshot. Long document extraction continues in the isolated worker. [Chat request flow](docs/CHAT_FIRST_ARCHITECTURE.md) · [Refinement report](docs/V051_REFINEMENT_REPORT.md)

## V0.4.2 chat and privacy

The message endpoint negotiates newline-delimited progress events with the browser. The stream carries fixed activity labels and a validated final result. Routing starts in automatic mode. SQLite stores the optional local-only choice by account or guest session. The backend rechecks the preference before live model calls and public searches from chat, and separates eligible online history from on-device context. [Web search](docs/WEB_SEARCH_ARCHITECTURE.md) · [Memory and scheduler](docs/MEMORY_AND_PROACTIVE_ASSISTANCE.md)

## V0.4 conversational entry point

Guest and patient entry opens chat. Doctor and operator navigation includes role-specific assistants. A LangGraph care flow identifies local intents before the general provider loop. The conversational registry calls fixed application handlers with the current request, and emits versioned cards. Expiring, session-bound confirmations protect writes. SQLite remains the shared source for chat and dashboards. [Chat-first architecture](docs/CHAT_FIRST_ARCHITECTURE.md) · [Model routing](docs/MODEL_ROUTING.md)

Track B extends that flow with a bounded local intent proposal for ambiguous workspace requests. The server resolves permitted tools and profile or case context independently of the model. Source-bounded MedGemma explanations can accompany authorized report transcriptions and private clinician drafts. Typed confirmations and execution-time consent remain the write boundary.

## Runtime boundaries

Vite proxies same-origin API requests to FastAPI. Both bind to loopback with default ports 5180 and 8780. The launcher supervises both. The in-process Gateway calls Groq or an operator-managed Ollama endpoint. Application readiness is independent of provider availability. The browser uses HTTP-only same-site sessions. SQLite stores password and session hashes, consent, workspaces and transcripts. The asset root is separate from database, cache and upload paths. Immutable reference indexes are read through SQLite's read-only URI with fingerprinted source proofs.

Model preparation is an explicit offline CLI operation using `data/datasets`. Its rights decisions, private raw input and versioned outputs are separate from `data/assets` and application records. Held-out synthetic cases and OCR fixtures are installed by their own receipt. The launcher reads no sibling repositories and has no model artifact provisioning path. [Dataset preparation](DATASET_PREPARATION.md) · [Model setup](MODEL_SETUP.md)

## Identity, consent and care

Each health record and report resolves to a patient or family profile. Family profiles have an account owner and separately revocable read or manage grants. A doctor accesses an accepted consultation only while the owner has active record consent and the doctor's professional revision is approved. Each chart category is checked at the point of access. The original upload endpoints enforce the same profile and report boundaries.

The development and Track B accounts require an explicit development flag and a loopback client. Track B uses the normal password hash and session policy. Disabling local development denies existing sessions for those addresses. Normal registration uses its own password rules. Guest measurements are keyed to a temporary session and removed with it.

Consultation state, sharing, availability and booking updates use SQLite immediate transactions. Slot and patient overlap checks run with the booking. Closure or sharing revocation removes future chart access and cancels upcoming visits. Reassignment closes the old request and confirms a new one with its own scope. Local operators use an admin role restricted to loopback. Admins can review separately stored professional evidence against its exact revision and change account state. Oversight reads only credential or operational metadata. Password recovery stores a time-limited single-use hash and revokes prior sessions on use.

A clinician dashboard can request a summary over currently shared observations. MedGemma can add source-bounded explanation alongside original lines. The backend rechecks the profile, consent and source content before creating the private draft. Emergency guidance and clinical approval remain deterministic.

A draft remains private through clarification and rejection. The reviewer approves the exact current revision before the patient can read and acknowledge it. Citation-backed drafts store source excerpts. Approved care plan and follow-up tasks persist with review history. The scheduler uses SQLite transactions at startup and every 20 seconds to expire temporary data, mark overdue tasks and post local notifications. The timeline projects authorized source records with timestamp, owner, scope and provenance. Owner corrections to the source flow through to subsequent reads.

## Assistant and retrieval

One LangGraph model node handles eligible conversation text and uses a bounded tool loop when appropriate. Medical scope and emergency checks run before inference. Ordinary general prompts can go directly to the provider. Trusted tool adapters return counts or fixed status to the model. A record request resolves the selected health profile against current grants and consent each time, including after OCR returns. Saved history stores a generic record-request label and omits private cards. A supported public topic or the last local tool category can resolve a short follow-up. Neither value enters provider history. Chat cards can prepare authorized changes for confirmation. The backend validates arguments, consent and the exact clinical revision through the same application handlers used by the workspaces.

Public evidence uses BM25, BGE-small vectors, reciprocal rank fusion and bounded MiniLM reranking across up to three query variants. Guideline and medication interaction paths apply source policy and date filtering. Index caches reuse verified metadata and vectors. Only allowlisted public query vectors are cached. Near-duplicate passages and shared spans are filtered before excerpt budgeting. A narrow explicit-opposition check flags distinct sources with conflicting literal wording. If cold warmup exceeds its time budget, the request can fall back to lexical evidence. Cancellation stops later phases and release. An active model operation may complete in the background.

## Discovery and OCR

The report path preserves verified page status, partial results and source spans for fields. Report chat binds to authorized records and separates literal transcriptions, printed flags, derived comparisons and optional local interpretation. The local worker provides bounded per-page progress, actionable errors and cancellation. [Extraction and sample verification](docs/V051_DOCUMENT_RELIABILITY.md)

Public discovery uses paced Overpass queries for city centres, an attributed cached India directory and separately identified institutional listings. Exact coordinates stay on the local path. Registered matching queries only published EzCare profiles and internal availability. Patient preference, specialty, locality, language, mode and listed fee are explainable. Public directory credentials remain unverified.

PDFs use direct extraction first, then page-selective OCR. The worker bounds file size, page count, memory and processing time. It rejects active or encrypted PDFs. Tesseract handles preprocessing, layout and orientation. Automatic mode can retry up to two uncertain pages or up to three pages of a small scanned table with one reused Paddle recognizer. A bounded alternate render can recover literal rows from an uncertain scan. The approved bundle supports English and Hindi. Tamil uses the optional approved Tesseract language pack. Engine scores, alternate text and user corrections are stored separately from original bytes. Guest reports expire after one hour. Explicit transfer into a newly registered patient account copies only current reports and measurements in one transaction.
