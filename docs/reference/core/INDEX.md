# Core historical references

This snapshot preserves the original Core product and research documents from commit `97db1fe7cd51e3693989b2c5b146235e58e2e315`. Simple's active architecture, roadmap, SQLite schema and workflows are documented in the root of the Simple repository.

- [PRD](docs/PRD.md), [SDD](docs/SDD.md), [Constitution](docs/CONSTITUTION.md), [Roadmap](docs/ROADMAP.md) and [threat model](docs/THREAT_MODEL.md)
- [E4 evaluation results](docs/knowledge/E4_EVALUATION_RESULTS.md), [E4 independent review](docs/knowledge/E4_INDEPENDENT_REVIEW.md) and [E5 service design](docs/knowledge/E5_RETRIEVAL_SERVICE.md)
- [Dataset inventory](docs/knowledge/DATASET_INVENTORY.md), [source registry](data/registry/sources.json), [licensing decisions](docs/knowledge/DATASET_RIGHTS_MATRIX.md) and [pretraining engineering](docs/PRETRAINING_ENGINEERING.md)
- [Document workflow](docs/knowledge/V0_2_4_REPORTS.md), [Phase F findings](docs/evaluation/PHASE_F_FINDINGS.md) and [historical status](STATUS.md)

The private retirement archive is under `data/audit/core-retirement`. It stores Core's Git bundle, research files and their logical paths. The dated Wikipedia raw dump and index are on `E:\EzCare-Core-Archive`. The research packages are offline references. Their provenance, consent, license and operation-specific restrictions still apply. The original links in these documents reflect Core's layout. Links to its historical source code, tests and assets resolve after restoring the corresponding archive.

## Recovery

From Simple, verify the archives and their pinned manifests.

```powershell
.\.venv\Scripts\python.exe -m scripts.verify_core_retirement --external
```

To recover Core's tracked files and 50 commits, clone the private bundle into a new directory. Inspect the archived dependencies before running historic tooling.

```powershell
git clone --branch main .\data\audit\core-retirement\core-history.bundle <new-directory>
```

For a specific research file, find its original `source` path in `core-migration-manifest.jsonl`. The `destination` gives the exact Simple path, or the ZIP path followed by `!/` and the archive member. Multiple source paths can intentionally map to the same member. Restore a member beneath the recovered repository at its original `source` path and confirm its SHA-256. `historical-sources-manifest.json` and `external-wikimedia-manifest.json` supersede the initial disposition for the exact paths listed in those supplemental receipts.

See the [retirement report](../../../CORE_RETIREMENT_REPORT.md) for exclusions, storage and verification.
