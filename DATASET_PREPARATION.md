# Dataset preparation

The existing `data/assets` bundle provides general evidence, maps, terminology, encoders and OCR assets. The preparation CLI uses a separate directory under ignored `data/datasets`. The application database and uploads are outside that directory. Evaluation fixtures install under `evaluation/reference-v1`. Use `raw` for exact authorized input files and `prepared/<version>` for normalized JSONL, quarantine decisions and receipts. Keep incoming content immutable.

```powershell
.\.venv\Scripts\python.exe -m scripts.migrate_evaluation --workspace ..
.\.venv\Scripts\python.exe -m scripts.migrate_evaluation --verify
.\.venv\Scripts\python.exe -m scripts.prepare_datasets --manifest data/datasets/source-manifest.json --frozen-families data/datasets/frozen-families.json
```

The first command is a one-time import from the owner’s reference checkouts. The other two commands run inside Simple. The preparation command expects user-supplied inputs and reviewed rights. It performs no downloads.

For the verified local installation, `--verify` is sufficient. The [Core retirement references](docs/reference/core/INDEX.md) carry historical datasets offline and preserve their existing holds. Only individually approved inputs belong in `data/datasets/raw`.

## Manifest and input contract

The manifest contains `version: 1` and a `sources` array. Each entry specifies `id`, a stable `family` grouping exact versions and related source material, a path relative to `data/datasets/raw`, the source file SHA-256, `license`, `license_url`, a `review_ref`, a `task` and an `operation`. Include the original `source_url` for web publications so URL aliases can share a split. The `permissions` object records decisions separately for `training`, `evaluation` and `retrieval`. A source enters the requested operation only if its permission is `approved`, privacy is `reviewed_clear`, quality is `reviewed`, and `clinical_review` is `reviewed` or `synthetic_nonclinical`. These values are owner and reviewer decisions. Preserve the written decision behind each reference. For each external evaluation pack, carry its known family IDs into `frozen-families.json`, a JSON array of strings. The migrated Model family file already uses that shape.

- UTF-8 TXT and static PDFs supply original prose. The PDF path extracts the existing text layer. Use the existing document extraction and human review workflow to prepare any approved scanned material before ingestion.
- JSONL accepts `text` for reviewed prose or `prompt`/`response` and `question`/`answer` for independently authored pairs. The pipeline preserves literal numbers, units and negation. Medical aliases such as HbA1c are normalized as metadata only. It creates no answers or clinical labels.
- Supported tasks are continued pretraining, supervised fine-tuning, instruction following, medical QA, medical terminology, agentic tool calling, report understanding, safety and uncertainty, and RAG retrieval or evaluation. Use `continued_pretraining`, `supervised_fine_tuning`, `instruction_following`, `medical_qa`, `medical_terminology`, `agentic_tool_calling`, `report_understanding`, `safety_uncertainty` and `rag_retrieval` as IDs. Training formats beyond continued pretraining require reviewed pairs.
- Positive privacy signals and review failures produce metadata-only quarantine rows. Personal names, de-identification quality, publisher scope and clinical correctness still need human review.
- Exact normalized duplicates, the same family, the same source file and matching prompt wording share a partition. Near duplicate wording is checked by the overlap of four-token sequences. If a component contains evaluation material or falls under a frozen family, it is excluded from training and retrieval. Cross-language paraphrases, very short examples and unseen private evaluation text remain manual checks.
- Published JSONL separates `train`, `validation`, `held_out`, `retrieval` and `quarantine`. Only evaluation-approved rows are emitted to held-out evaluation. Training-approved families are assigned deterministically to training or validation. The receipt fingerprints the input manifest, frozen list, preparation script and every output. Use `--tokenizer <existing tokenizer.json>` for actual counts from an existing tokenizer. The default count is whitespace units.
- The local tool is bounded to 64 sources, 48 MB of files and 1,200 rows per invocation. For a larger program, preserve the cross-batch family ledger and near-duplicate quarantine across all batches before combining them.

A prepared training partition records the owner’s input decisions and the export result. It grants no authority to run training or deploy a model. The current medical corpus has zero training-cleared records.
