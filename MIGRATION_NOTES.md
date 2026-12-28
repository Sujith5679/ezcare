# EzCare Simple migration notes

The isolated build was based on Core `97db1fe`, Gateway `2b909dd` plus the existing local Ollama adapter, and inspection of Model’s dataset and serving boundaries. Model’s workspace had no committed HEAD, and its serving scaffold supplies no runnable endpoint. The existing project trees were treated as read-only sources.

## Selectively retained source

| Original source | Simple location and change |
| --- | --- |
| Core `documents/ocr.py`, `windows_extract.ps1`, `worker.py`, `pipeline.py`, `contracts.py`, `analysis.py` | `backend/services/documents/`. Kept local OCR, PDF extraction, field parsing and contracts. Adapted worker launch paths and removed unused clinical dependencies. |
| Core `knowledge/selection/execution_resources.py` | Only the Windows OCR worker containment and filtered environment in `backend/services/documents/resources.py`. |
| Core `discovery/{local_map,contracts,ranking,official_html}.py` and OSM parsing in `discovery/adapters.py` | `backend/services/discovery/`, with a new bounded live client and read-only snapshot path. |
| Core `knowledge/retrieval/ranking.py`, archive and pharmacology reader paths, integrated terminology search | Retained rank fusion and reranking in `backend/rag/ranking.py`. Adapted the index, passage and terminology readers for local Simple configuration. |
| Core `orchestration/policy.py`, `knowledge/agentic/planning.py`, LangGraph answer workflow | Reused the finite-graph and emergency-pattern approach in the Simple assistant. |
| Core `frontend/src/features/workspace/WorkspaceIcon.tsx` and `frontend/src/sandbox-hero.jpg` | `frontend/src/components/Icon.tsx` and `frontend/src/styles/hero.jpg`. Retained the local Core landing photo and icon set. The interface and API integrations were rebuilt. |
| Gateway Groq model/endpoint, Ollama local endpoint, timeouts and failure handling | New native function-call adapter in `backend/providers/chat.py`. Gateway’s existing JSON-only adapter treats tool calls as invalid output, so the native tool wire format needed a new adapter. |

The SQLite schema, password and session handling, API routes, LangGraph tool dispatch, React flows, launcher and focused integration tests are Simple code. Supabase, PostgreSQL, pgvector, Docker, JWT management, MFA/TOTP, the previous research execution framework, test fixtures, old environments, build outputs, secrets and private data were not migrated. The original repositories’ licensing terms still cover their source. A combined redistribution licence for this local rebuild has not been established.

## Read-only datasets and runtime paths

Paths below are relative to `KNOWLEDGE_DATA_PATH`. The startup script performs no ingestion or model downloads.

| Path | Use and scope |
| --- | --- |
| `local-data/pretraining-education/reference-active.json` → `<generation>/education.sqlite3` | Activated acquired archive with 2,550 vectors across 2,235 documents in the source activation receipt. Local educational display under item-specific provenance and terms. |
| `local-data/product-integration-001/active.json` → `indexes/<generation>/vectors.sqlite3` | Activated pharmacology index with 924 vectors from the permitted BCcampus/Open RN book projection. Local educational display. |
| `data/datasets/` and retained normalized records under `data/corpus/` | Exact indexed text verification. Only individually bound normalized records are read. |
| `data/models/embeddings/bge_small/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` | MIT-licensed BGE-small-en-v1.5 weights and tokenizer, used for query embeddings. |
| `data/models/embeddings/minilm_reranker/233902d25c440f23af6f7d6e94d2946bac0bee0a` | Apache-2.0 MiniLM-L6-v2 cross-encoder, used on a bounded prefix. |
| `local-data/integrated-execution-001/terminology.{json,sqlite3}` | LOINC 2.83 and small RxNorm subset. Exact candidate lookup only. |
| `local-data/pretraining-runtime/geofabrik-india/directory.json` → `<snapshot>.sqlite3` | India map snapshot with 81,293 ODbL healthcare features. The raw map archive remains external to Simple. |
| `local-data/integrated-execution-001/regional-directory.json` | Reviewed institutional listings for Bengaluru, Chennai and Vellore. |
| `local-data/workspace-redesign/delhi-directory.json` | Reviewed Delhi government hospital snapshot for offline use and live fallback. |
| `local-data/ocr/tesseract/tesseract.exe`, plus its installed language files | Tesseract runtime for scanned and printed documents. The compatible Microsoft DLLs for the embedding runtime are read from `local-data/b1-native-runtime` when their hashes match. |
| `local-data/pretraining-runtime/ollama/models` | Optional existing model store under the local Ollama installation. MedGemma weights are private and remain subject to their model terms. |

Source excerpts carry a title, publisher, licence, attribution, source URL, original locator, version, generation and content hash. Core’s stage-only collections, older experimental indexes and training candidates stay outside the query surface. Licence terms and activation scope govern provider sharing, training and redistribution independently. [Core source rights matrix](../ezcare%20core/docs/knowledge/DATASET_RIGHTS_MATRIX.md) · [Core activation receipts and source coverage](../ezcare%20core/docs/PRETRAINING_ENGINEERING.md)

## Incremental ingestion

Use `.venv\Scripts\python.exe -m scripts.ingest <manifest.json>` for a reviewed local batch. Each manifest entry names a path relative to Simple’s `data/knowledge/sources/`, its SHA-256 and `local_display_approved: true`. Add `"storage": "core"` to reference an existing normalized file relative to Core’s `data/`. The script reads normalized English CC BY 4.0 or CC0 material with completed source review and checks flags and exact bytes. It reuses identical verified vectors, skips duplicate passages, and encodes new passages into Simple’s `data/knowledge/approved-local.sqlite3`. The original databases are read-only. Source, rights and privacy review are the owner’s responsibility before preparing a manifest.
