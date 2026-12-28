# EzCare Simple architecture

## Runtime boundaries

Vite binds to `127.0.0.1:5180` and proxies same-origin API requests to FastAPI on `127.0.0.1:8780`. The launcher supervises both and can also start a bundled loopback Ollama process. The browser uses HTTP-only same-site sessions. SQLite stores password and session hashes, consent, workspaces and transcripts. The asset root is separate from database, cache and upload paths. Immutable reference indexes are read through SQLite's read-only URI with fingerprinted source proofs.

## Identity, consent and care

Each health record and report resolves to a patient or family profile. Family profiles have an account owner and separately revocable read or manage grants. A doctor accesses an accepted consultation only while the owner has active record consent and the doctor's professional revision is approved. Each chart category is checked at the point of access. The original upload endpoints enforce the same profile and report boundaries.

Consultation acceptance, scope changes and appointment changes run inside SQLite immediate transactions. Slot and patient overlap checks run in the same transaction as the booking. Sharing revocation removes access and cancels future appointments for that association. Doctor verification is an owner-operated CLI action against an exact revision and exists separately from self-entered profile details.

A clinician dashboard can request an extractive chart summary. On Ollama, the model may select identifiers of records already shared with that doctor. The application renders those original lines and rechecks permissions and source snapshot before creating a private draft. The chart is never sent to Groq. Standard symptom questions and explicit emergency guidance are deterministic. Optional local AI selects from the fixed preparation question list. It cannot classify urgency, diagnose or publish recommendations.

A draft remains private through clarification and rejection. The reviewer must explicitly approve the current revision. Approved items become visible to the relevant patient account and may be acknowledged. A follow-up can create a due reminder and a local notification. Reminder and notification operations do not send external messages.

## Assistant and retrieval

One LangGraph model node handles eligible conversation text and uses a bounded tool loop when appropriate. Medical scope and emergency checks run before inference. Ordinary general prompts can go directly to the provider. Trusted tool adapters return counts or status to the model. Authorized patient data, OCR content and medical evidence cards are rendered locally. Saved history omits private tool cards. Tools that show appointments or enrolled profiles direct the user to the workspace to confirm any state change.

Public evidence retrieval uses BM25 candidates, dense BGE-small search, reciprocal rank fusion, and bounded MiniLM reranking. Topic aliases and limited splitting create at most three query forms. Guideline and medication interaction paths apply scoped relevance rules and optional source-date filtering. A public index-generation cache reuses verified vectors and metadata. Verified exact passages are deduplicated by document and span, and a bounded context retains source text and offsets. Async cancellation stops later phases and prevents release; a running local inference operation may complete in the background. Provider, retrieval and OCR failures are surfaced without manufacturing evidence.

## Discovery and OCR

Discovery uses a paced Overpass request for public city centres, a cached India directory with OpenStreetMap attribution, and separately identified institutional listings. Exact coordinates stay on the local directory path. Doctor credentials in public maps are unverified.

PDFs use direct extraction first, then page-selective OCR when needed. The worker bounds document size, PDF pages, subprocess memory and processing time. It rejects active/encrypted PDF structures. Tesseract uses original-coordinate layout, preprocessing, deskew and orientation. Optional offline PaddleOCR is a one-page fallback for uncertain extraction. Alternate OCR text and a review note are retained when recognized transcriptions differ. Scores are uncalibrated engine evidence. The original file, reported text and user corrections are stored separately. Guest uploads are session scoped and expire after one hour.
