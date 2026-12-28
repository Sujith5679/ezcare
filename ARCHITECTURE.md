# EzCare Simple architecture

## Runtime boundaries

Vite proxies same-origin API requests to FastAPI. Both bind to loopback with default ports 5180 and 8780. The launcher supervises both. The inference adapter calls Groq or an operator-managed Ollama endpoint. Application readiness is independent of inference availability. The browser uses HTTP-only same-site sessions. SQLite stores password and session hashes, consent, workspaces and transcripts. The asset root is separate from database, cache and upload paths. Immutable reference indexes are read through SQLite's read-only URI with fingerprinted source proofs.

Model preparation is an explicit offline CLI operation using `data/datasets`. Its rights decisions, private raw input and versioned outputs are separate from `data/assets` and application records. Held-out synthetic cases and OCR fixtures are installed by their own receipt. The launcher reads no sibling repositories and has no model artifact provisioning path. [Dataset preparation](DATASET_PREPARATION.md) · [Model setup](MODEL_SETUP.md)

## Identity, consent and care

Each health record and report resolves to a patient or family profile. Family profiles have an account owner and separately revocable read or manage grants. A doctor accesses an accepted consultation only while the owner has active record consent and the doctor's professional revision is approved. Each chart category is checked at the point of access. The original upload endpoints enforce the same profile and report boundaries.

The two fixed development account addresses require a private hash file, an explicit environment flag and a loopback client. Disabling the flag invalidates their sessions. Normal registration uses its own password rules. Changing a regular account password revokes previous sessions. Guest measurements are keyed to a temporary session and removed with it.

Consultation acceptance, scope changes and appointment changes run inside SQLite immediate transactions. Slot and patient overlap checks run in the same transaction as the booking. Sharing revocation removes access and cancels future appointments for that association. Doctor verification is an owner-operated CLI action against an exact revision and exists separately from self-entered profile details.

A clinician dashboard can request an extractive chart summary. On Ollama, the model may select identifiers of records already shared with that doctor. The application renders those original lines and rechecks permissions and source snapshot before creating a private draft. The chart is never sent to Groq. Standard symptom questions and explicit emergency guidance are deterministic. Optional local AI selects from the fixed preparation question list. It cannot classify urgency, diagnose or publish recommendations.

A draft remains private through clarification and rejection. The reviewer must explicitly approve the current revision. Approved items become visible to the relevant patient account and may be acknowledged. A follow-up can create a due reminder and a local notification. Reminder and notification operations do not send external messages.

## Assistant and retrieval

One LangGraph model node handles eligible conversation text and uses a bounded tool loop when appropriate. Medical scope and emergency checks run before inference. Ordinary general prompts can go directly to the provider. Trusted tool adapters return counts or fixed status to the model. A record request resolves the selected health profile against current grants and consent each time, including after OCR returns. Saved history stores a generic record-request label and omits private cards. A supported public topic or the last local tool category can resolve a short follow-up. Neither value enters provider history. Tools direct the user to the workspace for any state change.

Public evidence retrieval uses BM25 candidates, dense BGE-small search, reciprocal rank fusion, and bounded MiniLM reranking. Topic aliases and splitting produce up to three query forms. For multi-topic questions the final selection seeks a source for each explicit topic. Guideline and medication interaction paths apply scoped relevance rules and optional source-date filtering. The index-generation cache reuses verified vectors and metadata. Query vectors are cached only for an allowlist of public terms. Exact passages are deduplicated by document and span and bounded by output length. A narrow wording check surfaces explicit opposition between different sources. It does not infer whether broader findings conflict. Cancellation prevents release and stops later phases. A running model operation may complete in the background.

## Discovery and OCR

Discovery uses a paced Overpass request for public city centres, a cached India directory with OpenStreetMap attribution, and separately identified institutional listings. Exact coordinates stay on the local directory path. Doctor credentials in public maps are unverified.

PDFs use direct extraction first, then page-selective OCR when needed. The worker bounds document size, PDF pages, subprocess memory and processing time. It rejects active or encrypted PDF structures. Tesseract uses original-coordinate layout, preprocessing, deskew and orientation. Automatic mode selects up to two uncertain pages for optional offline PaddleOCR, with one Paddle recognizer per document. It preserves alternate OCR text and review notes when transcriptions differ. Scores are uncalibrated engine evidence. The original file, extracted text and corrections are stored separately. Guest uploads are session scoped and expire after one hour.
