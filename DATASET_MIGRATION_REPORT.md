# Dataset migration and environment consolidation

EzCare Simple was clean at baseline commit `7c65c1f`. It already owned the compatible educational and pharmacology indexes, source proof database, LOINC/RxNorm projection, India listings, embedding and reranking weights, and OCR engines and models. Consolidation retained those assets. The pre-change receipt verified 102 retained files totaling 498,149,189 bytes. The updated receipt and a post-move verification checked the same 102 files independently.

## Transfers and holds

| Transfer | Verified result |
| --- | --- |
| Core OCR fixture collection | Ten original synthetic documents, plus the source SHA-256 manifest. All files matched that manifest. Images opened through Pillow, PDF pages parsed and the plain-text fixture was inspected. |
| Model application engineering evaluation | Eight held-out cases and their frozen family identifiers. The JSONL matched the documented Model SHA-256 and had eight unique case IDs. |
| Combined incremental migration | Thirteen files, 701,116 bytes, including provenance. Installed under `data/datasets/evaluation/reference-v1`. Files are outside Git. [Content receipt](docs/evaluation/reference-fixtures.json) |
| Existing E4, E5, V0.2 and training-review artifacts | Historical material stays with its original source and existing Simple provenance. The census contains counts and structure. The additional Core generations, restricted raw sources, duplicates, staged Q&A and 2,224 uncleared instruction candidates were kept as reference holdings. No new corpus was activated. |

Reproduce the fixture copy with `python -m scripts.migrate_evaluation --workspace ..`, then verify it independently with `python -m scripts.migrate_evaluation --verify`. Use `python -m scripts.setup_assets --verify` for the runtime bundle. A legacy bundle import skips inference artifacts and verifies all retained members. A clean one-time Core-to-Simple rebuild produced 102 verified files with inference omitted. Runtime uses local Simple assets.

## Local inference quarantine

Automatic approval review rejected permanent deletion without exact confirmation. A same-volume move removed the confirmed packages from the application and Core runtime locations. `data/audit/ollama-quarantine/restore-map.json` records the original and current paths. The move is reversible. It freed **0 bytes**.

| Original path, relative to the EzCare workspace | Bytes relocated |
| --- | ---: |
| `ezcare-simple/data/assets/local-data/pretraining-runtime/ollama` | 6,738,582,207 |
| `ezcare core/local-data/pretraining-runtime/ollama/ollama.exe` | 50,074,504 |
| `ezcare core/local-data/pretraining-runtime/ollama/lib` | 47,933,593 |
| `ezcare core/local-data/pretraining-runtime/ollama/models` | 6,640,574,580 |
| `ezcare core/local-data/pretraining-runtime/ollama-v0.40.26-windows-amd64.zip` | 1,812,044,673 |
| **Total** | **15,289,209,557** |

The active Simple launcher and asset importer no longer provision local inference. The audit found no Ollama listener or EzCare inference process to stop. Core inference logs and the user-profile `.ollama` directory remain at their original locations. The user-profile directory held identity files and no model store. The audit found no matching Windows installation, persistent Ollama environment setting or matching temporary/download archive in the checked directories. Independent or unclassified assets were outside the move. [Manual setup](MODEL_SETUP.md)

The reference store never feeds private care data into training. The source registry, old manifest and original reports remain available for reproducibility. The [inventory](DATASET_INVENTORY.md) records the rights and storage boundaries.
