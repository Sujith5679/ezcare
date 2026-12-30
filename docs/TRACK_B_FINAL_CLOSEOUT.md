# EzCare v0.5.0 Track B final closeout

**Release decision.** Track B is closed at `v0.5.0` and application development is frozen. The release serves loopback-only research with fictional data. The four role journeys, both inference paths and recovery procedures ran on this workstation. Clinical safety and accuracy remain unvalidated. Independent clinical and safety review, production doctor and administrator MFA, and external care actions require separate authorization.

## Completed and verified

| Previous gap | V0.5 change and verification |
| --- | --- |
| Implicit and mixed chat requests | Added deterministic visit-time and family-profile phrasing in English, Hindi and Tamil. Known and model-proposed clauses retain their order within a three-action limit. Conversational replies after directory searches no longer become arbitrary locations. Selected report follow-ups resolve through the existing authorized view. A declined instruction and a vague follow-up to a write do not reopen that action. |
| Tool chaining, recovery and progress | Native chaining keeps typed results from multiple successful tools. Protocol tests exercise invalid arguments followed by a corrected chain. The application tool registry continues to validate arguments and results, authorize reads, and bind writes to explicit confirmation. Edge verified cancellation, retry, booking, synchronized reads, and a clinician-approved draft. The stream sends bounded activity events and one validated reply or a recoverable error. |
| Retrieval relevance and claim support | Expanded local Hindi and Tamil query aliases, added titles to reranking, tightened guideline relevance and semantic filtering, and suppressed repeats by source section. Local MedGemma can select exact reference statements by index. The server renders their original text with the associated citation and abstains when the selected evidence is insufficient. Literal contradiction checks retain decimal values and scope wording. General chat still takes the conversational path when retrieval is unnecessary. |
| Scanned report regression | An alternate high-contrast render and geometry-based row alignment recovered the missing literal range. The result keeps its engine, location and review note alongside the original upload and alternate text. The real three-page PDF upload returned HTTP 201 in 34.82 seconds, produced nine rows and retained the exact original bytes. PaddleOCR now downsizes large phone images within its processing bounds and maps boxes back to original coordinates. |
| Local voice, multilingual controls and accessibility | Added Windows SAPI dictation behind the existing browser-local recognizer. The fallback checks language support before asking for the microphone, uses bounded in-memory PCM, and leaves the result in the editable composer. Added Hindi and Tamil chat, privacy, sign-in, report and voice labels. Edge exercised the keyboard skip link, named composer and conversation log, microphone denial, synthetic transcription into the composer, playback and the missing Tamil speech pack. |
| Local recovery | The launcher restart preserved the guest transcript, local-only choice and original report bytes. Restoring the checksummed snapshot into a separate database passed integrity and seven table-count checks, invalidated sessions and recovery codes, and allowed a fresh loopback patient sign-in and report read. The approved asset-bundle check verified 102 files. |

The browser runs reused the V0.3, V0.4 and V0.4.2 suites. They covered guest onboarding and report transfer with consent, patient and doctor registrations, credential clarification and local approval, admin suspension and reactivation, registered discovery, consultation scopes, booking, reminders, symptom intake and emergency guidance, clinical draft revision and release, patient acknowledgement, and completion of a follow-up. Backend tests cover family scope, consent revocation, cross-account reads, unauthorized tool requests, scheduler catch-up, invalid uploads and reauthorization after inference. Detailed password, erasure and professional forms remain in their dedicated workspace routes.

Live `medgemma2:e4b` returned a grounded educational response through the normal chat API with one selected source statement and one citation. A separate general local turn returned a model response. Groq initially returned HTTP 401 with `invalid_api_key`. The replacement credential passed direct generation and a contextual follow-up that recalled the fictional character's name. In a live native chain, Groq called the terminology and medication tools in separate rounds. The app rendered both results, with one laboratory match and six medication candidates. The existing Europe PMC path returned six publication citations. An isolated run with no Groq credential returned HTTP 200 through live Ollama and reported `primary_unavailable`.

## Frozen benchmark comparison

The fixture code and expected values from V0.4.2 were retained. Citation integrity checks the source locator, link and excerpt fingerprint. Retrieval judgments use topic matches against source titles. These measurements describe engineering behavior.

| Measure | V0.4.2 | V0.5 |
| --- | ---: | ---: |
| Intent recognition, exact ordered actions | 33/34 | 34/34 |
| Deterministic intent recognition | 23/34 | 26/34 |
| Printed OCR, exact rows | 29/30 | 30/30 |
| Scanned PDF, exact rows within printed suite | 8/9 | 9/9 |
| Retrieval precision@3 | 0.4667 | 0.5667 |
| Retrieval recall@3 | 0.80 | 0.80 |
| Citation integrity | 23/23 | 22/22 |
| Backend tests | 45 | 51 |
| Frontend tests | 6 | 8 |
| Production build | Passed | Passed |

The previous implicit Hindi appointment miss passed. The additional intent set scored 12/12. All nine supplemental evidence checks passed, including one literal opposition, three scope or value controls, two insufficient-evidence cases and three topic checks. The frozen retrieval suite had zero unsupported-query hits. The final intent median rounded to 0.00 seconds because most clauses took the deterministic path. The slowest case took 28.84 seconds while the local model and other verification work shared the workstation.

The release reran the backend and frontend suites and the production build. All 51 backend and eight frontend tests passed, and the build succeeded. The benchmark inputs and closeout measurements were preserved.

An earlier V0.5 OCR run scored 26/30 while other CPU-heavy checks ran concurrently. The three-page scan used Tesseract on every page in that run. The repeat scored 30/30 with zero false rows and a 16.21-second median. The independent upload-path check also recovered 9/9 scanned rows. Throughput under sustained contention remains unevaluated.

## Partial evaluations and remaining dependencies

- Local voice uses the installed Windows English recognizer and voice. All three English synthesized phrases produced playable WAVs. Recognition matched one of three exactly. “Open my report” became “Although my report” and “Show my appointments” became “Chile appointments.” The virtual microphone journey transcribed “Check my notifications” exactly. Hindi and Tamil speech packs and physical microphone testing remain open.
- Core navigation and the primary controls gained Hindi and Tamil labels. Some legacy workspace forms, dynamic backend errors and evidence text are still English. Translation review by fluent readers and a hands-on screen-reader review remain open.
- The rotated phone-style JPEG recovered 3/3 exact value, unit and range combinations after the phone-specific PaddleOCR deskew pass, compared with 0/3 before that pass. The Hindi and Tamil printed fixtures each recovered 1/1 exact combinations. In the authored pen-stroke table, Tesseract recovered 2/3 exact combinations and read `0.5-1.2` as `@.5-1.2`. PaddleOCR recovered 3/3. The MedGemma crop matched 3/3 names, values and units in 31.53 seconds. Its comparison skips reference ranges.
- These document fixtures measure extraction mechanics. Representative handwriting, difficult camera images and multilingual clinical reports require additional approved fixtures. OCR engine confidence is a recognition score. A person must verify readings and corrections against the original.
- Broader claim entailment, resolution of medical disagreement, translation accuracy and clinical reasoning require reviewed evidence and independent clinical evaluation. The application retains its existing fictional workflow, access controls and exact-revision approval. Public deployment, external booking, remote MCP and training remain outside this closeout.

## Startup and verification

Run from `ezcare-simple` with 64-bit Python 3.13 on Windows, Node 24.15 LTS or Node 26+, and the approved local bundle. The launcher installs pinned code dependencies. The README lists environment variable defaults and optional profiles. [Setup and environment](../README.md#start)

1. Start the installed Ollama service for the local model and confirm `ollama list` shows the configured `OLLAMA_MEDICAL_MODEL`. Omit Ollama to exercise deterministic and local reference features during a model outage. Set a valid authorized free-only `GROQ_API_KEY` in the ignored `.env` if verifying the online path.
2. Start with `.\start.ps1` and open `http://127.0.0.1:5180`. The API uses port 8780. Stop the launcher with Ctrl+C. The [README](../README.md) explains optional account provisioning and backup commands.
3. For a separate test instance, set `DATABASE_PATH` to a new ignored path such as `data/audit/v05/browser-journeys.sqlite3` and set unused `EZCARE_UI_PORT` and `EZCARE_API_PORT` values. With those settings and `EZCARE_LOCAL_DEVELOPMENT=1`, run `.\.venv\Scripts\python.exe -m scripts.seed_track_b` and provision a fictional administrator using `scripts.configure_admin`. Use the same ports and database for the launcher and backup commands.

```powershell
New-Item -ItemType Directory -Force data/audit/v05 | Out-Null
.\.venv\Scripts\python.exe -m scripts.setup_assets --verify
.\.venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m scripts.evaluate_v042 --live --output data/audit/v05/intents-frozen.json
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --only rag --output data/audit/v05/rag-frozen.json
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --only ocr --output data/audit/v05/ocr-frozen.json
foreach ($suite in 'intents','evidence','documents','speech') {
    .\.venv\Scripts\python.exe -m scripts.evaluate_v05 --section $suite --output "data/audit/v05/$suite-extra.json"
}
```

Run the CPU-heavy benchmarks serially for comparability. For the browser runs, point `EZCARE_SMOKE_OCR` to `data/fictional-labs.png` and set `EZCARE_V03_ADMIN` privately to a JSON object with the isolated operator's `email`, `name` and `password`. Run `node scripts/browser-smoke.mjs` once with `EZCARE_V03_BROWSER=1`, once with `EZCARE_V04_BROWSER=1`, and once with `EZCARE_TRACK_B_BROWSER=1` and `EZCARE_V042_BROWSER=1`. Unset each mode before selecting the next. The voice run uses `EZCARE_SMOKE_SPEECH=data/audit/v05/spoken-fixture.wav` generated by the speech benchmark. It expects the listed English Windows SAPI and missing Tamil speech configuration. The spoken phrase is fictional and the microphone device is virtual.

## Runtime and research recovery

Keep the approved runtime assets and the private research archive in their existing recovery locations. To restore the application on an authorized workstation, use the owner's checksummed asset ZIP at `data/ezcare-assets.zip` before first launch or run `scripts.setup_assets --install` with that ZIP. Verify the installed bundle with `scripts.setup_assets --verify`. Restore runtime-only assets from the authorized copy. The optional PaddleOCR environment, OS speech packs and independently managed Ollama server are local dependencies. Use `ollama list` to check the existing `medgemma2:e4b` installation. [Asset migration](../MIGRATION_NOTES.md) · [Model setup](../MODEL_SETUP.md)

For the release, the approved bundle was exported to private `data/backups/ezcare-v0.5-runtime-assets.zip` with a separate SHA-256 receipt. Read-back verified all 102 member hashes. The pre-existing isolated SQLite backup also matched its checksum. Both prepared dataset versions matched their receipts across ten output files, and both training exports are empty. The installed original engineering fixtures and archived V0.5 benchmark JSON passed their receipt or read-back checks.

The owner-authorized Tamil OCR inference pack uses Tesseract `tessdata_fast` 4.1.0 under Apache-2.0. The checksum of the existing `tam.traineddata` is `d02fbec24be4b07e32e80d0ccfc3b6b67a3c5d61c9d0a7c8532677990912c6ec`. Restore it and its license from the approved copy into ignored `data/ocr-tamil` with the installed `eng.traineddata` and `osd.traineddata`. An operator may instead supply a compatible `TESSDATA_PREFIX`. English and Hindi continue to use the approved default files. [Tamil inference release](https://github.com/tesseract-ocr/tessdata_fast/tree/4.1.0)

Core's private history bundle, research ZIPs and manifests remain under `data/audit/core-retirement`. The external Wikimedia snapshot and index remain on the recorded archive volume. The release rechecked the complete Git bundle, 174 reference files, 88,211 archive members, 40 installed copies and both external files. Use `scripts.verify_core_retirement --external` to repeat the archive checks and `scripts.migrate_evaluation --verify` for the installed engineering fixtures. To recover a specific research file or clone the historical bundle, use the archive's source-to-destination ledger. [Archive recovery](reference/core/INDEX.md#recovery)

The release audit covered tracked paths and reachable history, checked sensitive formats and credential patterns, and reviewed the landing-page artwork and screenshots. Local credentials, application databases, OCR uploads, restricted datasets, weights, detailed run JSON and test screenshots are kept in ignored or external storage. The source release did not alter patient or doctor records, download datasets or weights, or deploy the application.

## Track A handover

Track A is paused after A1. The first step after a new owner authorization is section 4, step 1 of the feasibility report. Confirm the zero-charge hardware allocation, model terms, exact stack and model revisions, private checkpoint storage, and the digest and seed for a new synthetic non-medical text split. The proposed mechanics test uses 32–64 original synthetic examples. Use the existing pass and stop conditions. The audit found zero approved medical training examples. [Resumption preflight](TRACK_A_A1_FEASIBILITY.md#4-proposed-qlora-mechanics-experiment) · [A1 dataset audit](TRACK_A_A1_DATASET_AUDIT.md)

Detailed run JSON, screenshots and isolated restoration probes remain under ignored `data` paths. The existing application database, approved asset bundle and accounts were preserved.
