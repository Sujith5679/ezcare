# EzCare Simple product gap analysis

The current prototype reference is Simple at baseline `7c65c1f` plus this consolidation. The assessment used the actual route implementations, SQLite schemas, UI entry points, automated checks and retained engineering evidence. Core’s PRD, SDD, Constitution v1.1.0 and roadmap define the intended product and release obligations. Gateway’s contracts, provider adapters and status describe the earlier reusable boundary. Model’s source-family utilities, frozen evaluation cases, status and configuration describe model preparation. Their existence does not certify the Simple application.

## Application capabilities

| Capability | Status | Evidence and remaining gap |
| --- | --- | --- |
| Guest landing, education, reports and measurements | Implemented and verified | `main.tsx`, `Reports.tsx`, `GuestTracking.tsx` and the guest session tests exercise anonymous use, review and expiry. Rich multilingual onboarding remains a future goal. |
| Patient registration and onboarding | Implemented and verified | Registration, role assignment, consent setting, password change, session revocation and local-only sample isolation are covered. Email verification and recovery are missing for a release. |
| Doctor registration and verification | Partially implemented | Pending professional revisions and owner-operated exact-version review work in `api/workspace.py` and `scripts/review_doctor.py`. There is no reviewer portal, independent registry connection or production identity proofing. |
| Patient and doctor dashboard | Implemented and verified | `Dashboard.tsx` and `/api/dashboard` use actual appointments, records, reports and notifications. Edge covers both roles. |
| Medical records and report review | Implemented and verified | Authorized CRUD, original file access, review corrections and consent are tested. They serve fictional local workflows. Independent clinical extraction evaluation remains open. |
| Family and caregiver profiles | Implemented and verified | Scoped read/manage, selected-profile context and grant revocation are verified. A verified caregiver identity and guardianship workflow is missing. |
| Consent management | Implemented and verified | Explicit patient consent, per-case scope and revocation guard reads and cancel future shared appointments. Consent history/export and formal retention are release gaps. |
| Healthcare discovery | Implemented and verified | Live and cached OSM mapping and institutional references are separated from booking. Specialty, language, fees and confirmed availability are incomplete for automatic doctor matching. |
| Appointments and consultations | Implemented and verified | Confirmed local booking, move, cancellation, availability, sharing and role permissions are covered. Live video and external booking are deferred. |
| Clinical draft review and approval | Implemented and verified | Exact revision approval, clarification, rejection, acknowledgement and private visibility are tested. Independent formal clinical review and immutable audit export are missing. |
| Care plans, reminders and notifications | Implemented and verified | The local workflows work and can create an in-app due reminder. Durable background outreach and user delivery preferences remain deferred. |
| Progress tracking | Partially implemented | Guests and patients save dated literal measurements. Longitudinal checked trends, adherence, interoperable exports and deterioration workflows remain missing. |
| Admin workflow | Missing | The PRD calls for an admin portal. Verification is a local CLI and there is no end-to-end administrative UI. |

## AI and intelligence

| Capability | Status | Evidence and remaining gap |
| --- | --- | --- |
| Unified chatbot and agentic orchestration | Implemented and verified | LangGraph runs supported turns and bounds tool calls. Routes handle local consent and emergencies first. Groq tool selection is verified on a fictional scenario. Tool conformance across exact local model versions needs coverage. |
| Medical knowledge retrieval | Implemented and verified | BM25, BGE-small dense retrieval, rank fusion, MiniLM reranking, bounded alias and query decomposition, date/type filtering, fingerprinted source proof and caches exist in `backend/rag`. Compatible Core patterns were reused. |
| Citation correctness and evidence grounding | Implemented but insufficiently tested | V0.2 verified 23/23 emitted citations against installed proofs, recall@3 for expected topics was 0.80 and warm median was 0.23 seconds on its fixture screen. Topic labels and term agreement are proxies. Independent claim entailment, production-abstention, general source conflict and clinician review datasets are missing. |
| Patient-authorized retrieval | Implemented and verified | Family and record scope is rechecked at use and after OCR. Sensitive cards are generated locally. Authorization and revocation regressions are covered. Finer longitudinal record policies need separate design. |
| Contextual memory | Partially implemented | Bounded conversation history and previous public topic/tool hints cover basic follow-ups. No longitudinal AI memory, across-profile transfer or clinician-controlled memory export. |
| Medication understanding | Partially implemented | Exact RxNorm lookup and evidence excerpts function. Clarification of ambiguous brands, interactions, vernacular synonyms and graded abstention need expert evaluation. There is no dosing or prescribing workflow. |
| Report interpretation | Partially implemented | Direct text, Tesseract and optional PaddleOCR supply literal values, units, ranges, provenance and review notes. User review and expiry are tested. The blurred fixture lost one exact row and the cursive-type fixture lost two. Actual handwritten prescriptions and Hindi OCR quality still need evaluation. |
| Adaptive symptom intake and triage | Partially implemented | Deterministic emergency interruption and fixed preparation questions work. An optional local model selects prewritten questions. The adaptive history-aware intake and clinically tested multi-language triage goals are unmet. |
| Emergency escalation | Implemented but insufficiently tested | Model-offline rule paths and an emergency message are checked. Paraphrases, multi-language phrasing, timing and accessibility need holdout measures before a release. External dispatch is intentionally out of scope. |
| Clinical summaries and recommendations | Partially implemented | A doctor can draft an extractive summary from currently authorized chart lines. Independent diagnostic reasoning, differential diagnosis, treatment and investigation drafting are deferred pending safety and clinical review. |
| Follow-up assistance | Partially implemented | Local notes, appointments, approved follow-ups and due reminders work. Durable proactive check-in and deterioration escalation are missing. |

Core’s E4/E5 research included separately pinned experimental cohorts, benchmark and structured assessment tools. The archive and book paths in Simple are deliberately narrower. Core’s historical five synthetic OCR fixtures recovered 12/12 numeric fields with both engines on their test. Simple’s distinct V0.2 eight-document screen recovered 24/30 exact rows, 28/30 values and 30/30 units. The suites differ. There is no shared clinical ground truth or calibration of engine confidence. [V0.2 results](docs/evaluation/v02-comparison.json) · [Reference catalogue](DATASET_INVENTORY.md)

## Technical and release foundations

| Capability | Status | Evidence and remaining gap |
| --- | --- | --- |
| Independent runtime and provider adapters | Implemented and verified | A Windows loopback launcher and local SQLite serve the product. Typed, bounded adapters remain portable in principle. Gateway’s separate reusable version boundary and advanced provider lifecycle remain reference material. |
| Authentication, authorization and isolation | Implemented and verified for prototype scope | Password and session hashing, role and case checks, consent, isolated guest data and revocation are exercised. The constitution calls for clinician/admin MFA at release. Simple continues as a local synthetic PoC with the owner-requested lightweight authentication. A clinical release needs governance and a separate authentication decision. |
| Persistence, privacy and security | Implemented but insufficiently tested | SQLite persistence, upload expiry, caller isolation and provider data boundaries work in tested scenarios. Backup/restore, recovery, audit retention, privacy assessment, threat modeling and adversarial authorization review remain release work. |
| Dataset reproducibility and model preparation | Implemented but insufficiently tested | Hash-verified portable reference assets, offline preparation and synthetic leakage controls are verified. The actual medical training set has zero eligible records. Clinical review, publisher clearances and a representative frozen suite are dependencies. |
| Errors and resilience | Implemented but insufficiently tested | Local-chat absence, timeout, missing evidence, report failures and status surfaces work in tested paths. Sustained provider outages, spike/load tests and comprehensive failure recovery remain. |
| Accessibility and performance | Implemented but insufficiently tested | Keyboard focus, accessible labels, responsive navigation and Edge desktop/mobile checks exist. Independent assistive-technology review, WCAG audit, sustained concurrency and memory instrumentation remain. |
| Automated testing | Implemented but insufficiently tested | Backend, TypeScript, production build, browser checks and repeatable benchmark scripts are present. There is no dedicated frontend unit suite, multi-platform CI matrix or independent safety evaluation. |
| Deployment and distribution | Partially implemented | Windows local release and secure manual transfer are possible. Public or clinical deployment awaits governance, security, observability, signed releases and license review. |
| Docker, Supabase and mandatory microservices | Intentionally excluded due to architectural simplification | The active design uses a loopback modular monolith and SQLite. Any future deployment changes require a demonstrated need and owner review. |

Clinical safety, authorization and governance gates apply independently of software test results. Keep the original reference artifacts read-only and route remaining work through the [roadmap](ROADMAP.md).
