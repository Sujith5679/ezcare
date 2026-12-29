# Core retirement report

**SAFE TO DELETE CORE**

This verdict covers the original Core directory at the recorded revision and the archived scope listed below. Simple's runtime and development workflow are independent of Core. Keep the verified archive in Simple and both Wikimedia files on E: available. Core remains at its original path for the owner's review.

## Repositories and historical recovery

| Area checked | Result |
| --- | --- |
| Application and services | Compared Core's FastAPI and React workspaces, role and consent policy, scheduling, clinical drafts and monitoring with Simple at `9361001`. Simple uses its own implementation and SQLite schemas. Core's PostgreSQL/Supabase migrations, older frontend, application source and backend tests are recoverable from the Git bundle. |
| AI, RAG and OCR | Simple uses its own LangGraph orchestration, Groq and loopback Ollama adapters, retrieval indexes and OCR workers. Core's legacy agent policies, E4/E5 methods and measured artifacts, source eligibility, specialist OCR, assessment tooling and research-only RAG implementations are preserved in the Git bundle and offline research archive. |
| Product and architecture | Copied 174 tracked reference files, including the PRD, SDD, Constitution, roadmap, database and threat models, source rights, research reports and historical plans. Core's 33 tracked UI reference images are recoverable from the Git bundle. [Historical reference index](docs/reference/core/INDEX.md) |
| Local Git and configuration | Core `main` and its stored `origin/main` both pointed to `97db1fe7cd51e3693989b2c5b146235e58e2e315`. The bundle contains all 50 reachable commits. A bare clone, ref check and `git fsck --full` passed. The only uncommitted edit inserted a Groq key into `.env.example`. The same key already exists in Simple's ignored `.env`. The archived tracked template remains a template. Core's SMTP settings were disabled with no login configured. |
| Ignored and generated files | Reviewed physical inventory, Git status, source registries, exact packet receipts and historical run trees. The two Windows inventory views had disjoint access errors. A separate read-only check opened all 101 paths the initial pass could not enumerate. Additional files were caches, temporary uploads or generated tests, outside the authoritative dataset and run paths. Two Simple junctions target Simple's own dependencies in historical test folders. |

## Preserved datasets and artifacts

| Collection | Preserved material and verification |
| --- | --- |
| Master registry | Exact SQLite database with **85,669 item records**, 30,982 current versions and 86,899 artifact ledger rows. Extracted it from the ZIP and ran SQLite `quick_check`, which returned `ok`. The items include 48,615 pending, 6,032 rejected, 30 quarantined, six duplicate, three rights-review and one publisher-access-held entry. These are existing decisions. |
| Current raw and normalized corpus | Retained **30,729** current normalized payloads and the exact associated raw files where permitted. The registry and quality decisions preserve metadata for the **253** privacy-held documents whose normalized and corresponding raw payloads are excluded. Unique raw-path dispositions were 27,889 archived, one deduplicated, and 253 metadata-only. Holdings cover research, clinical guidance, textbooks, curated education and versions of associated source extracts. All archived registered files matched their journal size and SHA-256. |
| Historical raw and normalized sources | A separate archive holds 42 files outside the current version join. The pinned December 9 MedlinePlus Health Topics snapshot includes the original ZIP and 1,016 normalized records. The other 40 files are CC BY 4.0 Bookshelf material, including 20 historical normalized chapters and 20 raw XML files with the embedded license. Item exceptions and attribution are preserved. |
| Terminology and drug information | Preserved Orphadata's two releases, with 11,645 nomenclature entries and 529 relationships, the owner-held LOINC 2.83 ZIP with its embedded license, and the exact installed Simple LOINC/RxNorm projection. The projection contains 62,138 laboratory labels and 1,330 medication rows. Exact Open RN/BCcampus pharmacology source artifacts, candidate editions, provenance and review records remain private holdings. |
| Training preparation | Verified 2,224 distinct historical instruction candidates and their 2,224 metadata records after reading the archived JSONL. The historical split has 1,767 training-labelled, 234 validation-labelled and 223 evaluation-labelled examples. All are held, with **zero training-cleared records**. Candidate labels identify historical placement only. |
| English Wikipedia and India OpenStreetMap | Preserved the 55,245-article normalized Wikipedia run, journal, redirects and receipt. The dated raw Wikimedia dump and index add **27,417,603,654 bytes** on E:. Each source matched its recorded publisher SHA-1 and independent destination SHA-256. The dated Geofabrik India PBF and publisher metadata are in the research ZIP. The active Simple directory retains the independent 81,293-feature SQLite snapshot. |
| RAG, OCR and evaluation | Retained the 102-file Simple runtime receipt, ten synthetic Core OCR documents, the eight existing Model engineering cases, the E4 query/results snapshots, E5 design and recorded measurements, historical retrieval generations, synthetic benchmark material, and pinned experimental embedding artifacts. The existing Simple education and pharmacology vector generations and verified display proofs remain the only copied runtime knowledge scope. |

The private archives do not feed the application, dataset preparation or training by default. The audit captured provenance, license IDs, versions, receipts, review decisions, and sizes and SHA-256 hashes for retained files. Full JSONL parsing was applied to the registered processed data. SQLite, JSON, the original NLM ZIP, the historical XML license entries and the approved runtime receipts received format checks appropriate to each store. Medical and license decisions were carried forward from the original exact-source records.

## Storage and exact duplicates

Decimal GB are used below. Sizes reflect readable logical file bytes. Windows allocations can differ due to hard links, compression or concurrent temporary-file changes.

| Storage | Result |
| --- | ---: |
| Core before retirement | 50.06 GB measured in the larger inventory. This included 36.26 GB under `local-data`, 11.88 GB under `data`, 0.67 GB under `tools`, and 0.58 GB in the frontend. |
| Simple before consolidation | 18.62 GB, including the existing 15.29 GB Ollama quarantine and prior verification checkouts. |
| Simple after consolidation | 27.49 GB measured in the final inventory, including the archives, inventories and verification copies. |
| Free space before consolidation | C: 15.44 GB, D: 157.76 GB, E: 160.96 GB. |
| Free space after consolidation | C: 9.35 GB, D: 157.76 GB, E: 133.54 GB. Volume free space also reflects activity outside the audited directories. |
| New durable archive on C: | 8.25 GB research ZIP, 6.76 MB historical-source ZIP, and 139.48 MB Git bundle. The file-level manifest is 79.65 MB. |
| Verified duplicate source paths | 103 Core paths refer to an exact archived member rather than a second copy, saving 108.46 MB of logical payload. 44 Core paths match 40 distinct already-installed Simple files, covering 374.65 MB of logical payload. This includes exact RAG/OCR assets and fixtures. |
| New preserved bytes on E: | 27.42 GB for the two Wikimedia files, plus a checksum receipt. |
| Estimated C: recovery | Approximately 50 GB gross from manual removal of Core, or about 41 GB net relative to before consolidation after the new C: archive and audit files. No space has been reclaimed by deleting Core. The existing Ollama quarantine remains separate and is outside this estimate. |

Both research ZIPs are deduplicated at the member level wherever the exact comparison established identity. Original logical paths remain recorded. Historical cores, source versions and experimental indexes with different bytes were preserved when the research sets require them.

## Exclusions and remaining limits

- The 253 privacy or untrusted-content holds cover 506 raw and normalized paths. Their authoritative registry and quality records provide review status, identifiers and available hashes. The content remains outside the preservation set.
- Three SA Health raw pages are recorded with verified hashes and the existing item-level rights conflict. Two unmatched older NLM raw files retain their hashes and source-family references. The Springer title whose chapter-level rights remain unresolved retains its publisher catalogue and exact checksum. The six dispositions and reacquisition references are listed in `historical-sources-manifest.json`.
- Source credentials, old auth or browser state, temporary upload files, dependency and build caches, partial downloads, test replicas, and original Git object layout are excluded. Recover historical code and tracked fixtures from the Git bundle. The approved application data remains in Simple's own SQLite database and is outside this migration.
- Windows denied the temporary top-level Core rename. Verification therefore blocked reads of both the original and temporary Core paths in the Python and Node runtimes. The audit confirmed that intentional test reads were denied. The normal application workflows did not attempt a guarded Core read.
- No operator-managed Ollama server was listening on the checked default loopback port. The configured local provider adapter passed a real HTTP round-trip against a loopback Ollama protocol fixture. This establishes adapter independence. Running MedGemma inference with an installed model remains untested in this audit.
- Legacy import commands `setup_assets --from-core`, `migrate_evaluation --workspace` and `audit_datasets --workspace` still take explicit source roots. Ordinary startup, serving, dataset preparation and evaluation have no dependency on the original Core directory. A future historical reimport can use a restored Core layout. Older reference documents keep their original relative links.

## End-to-end verification

| Check | Observed result |
| --- | --- |
| Standalone launch | `.\start.ps1 -NoBrowser` served the browser and API on isolated loopback ports. The tests used a new fictional SQLite database. |
| Groq and RAG | Live general chat and contextual follow-up passed with a fictional prompt. The local hybrid path returned three citations. The separate frozen RAG evaluation reached precision@3 0.4667, recall@3 0.80, MRR 0.75, nDCG@3 0.7631, and 23/23 valid citations. |
| OCR and UI | Hindi OCR used the installed `eng+hin` Tesseract data. Edge passed guest report review and transfer, patient profile and booking, doctor credential revisions and draft approval, admin review, and follow-up completion. |
| Automated tests and preparation | 22 backend tests, 5 frontend tests and the production build passed. The prepared synthetic fixture produced one held-out item and zero training or retrieval items. All 102 asset files and the installed evaluation collection passed receipt verification. |
| Permissions | Repaired three previously owner-inaccessible Simple dataset folders without changing file content. Verified 26 hashes across the fixture folder and the two prepared versions. New dataset publications inherit the parent workspace permissions on Windows. |
| Archive read-back | `scripts.verify_core_retirement --external` verified 174 references, 88,211 archived members, 40 installed copies and both external Wikipedia files. |

## Receipts and recovery

- [Authoritative machine-readable migration receipt](data/audit/core-retirement/CORE_MIGRATION_MANIFEST.json)
- [File-by-file source and destination map](data/audit/core-retirement/core-migration-manifest.jsonl)
- [Historical source supplement](data/audit/core-retirement/historical-sources-manifest.json) and [external Wikimedia receipt](data/audit/core-retirement/external-wikimedia-manifest.json)
- [Runtime independence receipt](data/audit/core-retirement/independence-results.json) and [recovery instructions](docs/reference/core/INDEX.md)

The migration receipt points to the full inventories, exact archive hashes and extracted-registry verification. Before any manual deletion, confirm the recorded source revision and retain both archive locations. No datasets, model artifacts or Core contents were deleted.
