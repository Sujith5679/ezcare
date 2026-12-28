# EzCare Simple migration notes

## Independent installation

Simple is its own checkout at `https://github.com/Sujith5679/ezcare`. This iteration leaves the original Core, Gateway and Model working trees in place. The reference source revisions for the original Simple extraction were Core `97db1fe` and Gateway `2b909dd`. The inspected Model scaffold contains dataset and evaluation tooling and has no runnable serving endpoint.

The default asset root is `data/assets`, separate from SQLite and temporary uploads. Setup can produce a private portable bundle from approved source snapshots or import an existing verified bundle. The runtime requires neither the original repositories nor their virtual environments. Optional CPU PaddleOCR has its own local, reproducible installation at `data/paddle-runtime`.

The migration hashes the activated index and checks each candidate against its original normalized file, license, and exact text range. Simple preserves an exact, read-only citation proof bound to the original index packet fingerprint. The migration retains accepted snippets and source metadata rather than copying the full underlying corpora. Item-level licenses, local display conditions, and the original source hash remain relevant. Asset transfer is for authorized owners and destinations. Independent public redistribution approval is a separate decision.

V0.2 adds guest measurements through an additive SQLite migration. Existing workspaces can start with their current database. The optional local account bootstrap preserves existing account IDs and consent decisions. The app keeps the active patient profile in the current assistant request and reads it through the workspace authorization checks.

The bundled A1C and kidney-test cards are original educational summaries with section-level links and source review dates. Their content and fingerprints are generated directly from `backend/rag/reference_cards.py`. The review used NIH NIDDK's government patient-education material. Third-party source illustrations and case narratives were excluded. [The A1C Test & Diabetes](https://www.niddk.nih.gov/health-information/diagnostic-tests/a1c-test) · [Chronic Kidney Disease Tests & Diagnosis](https://www.niddk.nih.gov/health-information/kidney-disease/chronic-kidney-disease-ckd/tests-diagnosis) · [NIDDK copyright terms](https://www.niddk.nih.gov/copyright)

## Components

| Capability | Source and local implementation |
| --- | --- |
| Application shell and chat | Continued Simple's FastAPI, React, SQLite, authenticated accounts, sessions, native Groq and Ollama adapters and single LangGraph loop. Added patient and doctor pages using the existing interface components. |
| Connected care | Used Core's deterministic role, consent, scheduling and exact-revision approval patterns. Added Simple SQLite records for consultations, availability, sessions, cases, family scopes, clinical drafts, notifications and reminders. Core's PostgreSQL and Supabase mechanisms do not run in Simple. |
| Evidence | Retained Simple's validated education and pharmacology indexes, then adopted the working E4/E5 patterns for filtered retrieval, bounded corrective forms, rank fusion, static generation caching and reranking. Core's private benchmark indexes were not promoted. Original E4/E5 measured results and rights notes are preserved under the installed bundle's `provenance` directory. |
| OCR | Continued Simple's pypdf, PDFium, Tesseract, Windows fallback and exact field parsing. Adapted Core's optional PaddleOCR worker and English local PP-OCRv5 weights, added page bounds, fallback and provenance, and preserved the comparison from Core. |
| Discovery | Copied the India OpenStreetMap SQLite directory and reviewed institutional snapshots. Kept the existing read-only public map client. |
| Medical terminology | Copied the exact permitted LOINC 2.83 and RxNorm name projection and its receipt. That subset supports lookup and is not used for dosing decisions. |

## Installed assets

Paths below are relative to `data/assets`. The bundle is ignored by Git.

| Path or component | Contents |
| --- | --- |
| `bundle.json` | File sizes, SHA-256 fingerprints and source activation paths. |
| `proofs.sqlite3` | Filtered exact citation proofs bound to activated index generations and packet hashes. |
| `local-data/pretraining-education/` | Activated educational archive and receipt. Core counted 2,550 vectors across 2,235 documents before Simple's stricter excerpt validation. |
| `local-data/product-integration-001/` | Activated pharmacology vectors for the permitted BCcampus/Open RN projection. |
| `local-data/integrated-execution-001/` | Pinned LOINC and RxNorm terminology and regional institutional receipts. |
| `local-data/workspace-redesign/delhi-directory.json` | Four approved institutional fallback entries. |
| `local-data/pretraining-runtime/geofabrik-india/` | Offline SQLite snapshot receipt and directory for 81,293 mapped features. The source PBF and downloads are excluded. |
| `data/models/embeddings/` | BGE-small-en-v1.5 encoder and MiniLM-L6-v2 reranker, pinned and verified. |
| `local-data/ocr/`, `local-data/b1-native-runtime/` | Licensed Tesseract runtime and language data, and checksum-pinned app-local Microsoft runtime files. |
| `local-data/pretraining-runtime/paddle-models/` | Optional English PaddleOCR PP-OCRv5 CPU model files and local OpenMP dependency. |
| `provenance/` | Source rights, measured engineering reports, model provenance, and archived OCR evaluation evidence. |

Incremental ingestion uses `python -m scripts.ingest <manifest.json>`. Put individually reviewed normalized documents in `data/knowledge/sources/` and include local-display permission, relative paths and hashes in the manifest. New vectors go into `data/knowledge/approved-local.sqlite3`. The immutable copied indexes stay separate from the new SQLite projection. Only the explicit one-time migration command reads sibling assets.

The starter migrations now separate the application bundle from inference. Legacy ZIPs are accepted with their Ollama files omitted. Local inference is configured independently. [Consolidation report](DATASET_MIGRATION_REPORT.md) · [Model setup](MODEL_SETUP.md)

[OpenStreetMap attribution and ODbL](https://www.openstreetmap.org/copyright) · [LOINC license](https://loinc.org/kb/license/) · [PaddleOCR upstream license](https://github.com/PaddlePaddle/PaddleOCR/blob/main/LICENSE) · [Ollama local configuration](https://docs.ollama.com/faq) · [MedGemma terms](https://developers.google.com/health-ai-developer-foundations/terms)
