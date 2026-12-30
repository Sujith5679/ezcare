# EzCare Simple

EzCare Simple v0.5.0 is the frozen Track B release for local research with fictional data. Clinical safety and accuracy remain unvalidated. Use the application only as a research PoC.

Chat is the first view for guests and patients. Ask to review a report, record a measurement, find a registered doctor, manage an EzCare appointment or schedule a follow-up. Chat and the dashboards use the same records. Doctors and administrators also have a role-specific assistant.

React and Vite talk to a standalone FastAPI server on loopback. SQLite holds local workspaces, consent and transcripts. LangGraph handles chat routing and bounded tool calls. Backend services authorize record access and require explicit confirmation or clinician approval for changes. Groq handles eligible general prompts, Ollama serves local MedGemma, and permitted public lookups use existing directory and literature sources. **Chat privacy** lets the account or guest session keep processing local. [Architecture](ARCHITECTURE.md) · [Model routing](docs/MODEL_ROUTING.md) · [Tool registry](docs/TOOL_REGISTRY.md)

## Start

Use 64-bit Windows Python 3.13 and Node 24.15 LTS or Node 26+. On a new workstation, clone the release checkout.

```powershell
git clone --branch v0.5.0 https://github.com/Sujith5679/ezcare.git ezcare-simple
Set-Location ezcare-simple
```

If you have the approved private asset ZIP, place it at `data/ezcare-assets.zip` before first launch. For optional settings, copy `.env.example` to `.env` on a fresh checkout and edit that local copy. Run the launcher to install the pinned code dependencies and start the app.

```powershell
.\start.ps1
```

The launcher installs pinned Python and frontend dependencies on first use, installs a supplied private asset ZIP if present, and opens [EzCare Simple](http://127.0.0.1:5180). FastAPI listens on port 8780. Press Ctrl+C to stop the services started by the launcher. Use `-NoBrowser` to start without opening a browser.

If Windows blocks execution of the script for the current process, run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1`. If a port is occupied, set `EZCARE_UI_PORT` and `EZCARE_API_PORT` to two available loopback ports before running the launcher.

| Setting | Default or use |
| --- | --- |
| `CHAT_PROVIDER`, `CHAT_MODEL` | The default provider is `groq` and its default model is `openai/gpt-oss-20b`. Use `ollama` and the exact installed tag for a local primary provider. |
| `GROQ_API_KEY` | Optional. Supply an authorized free-only key in the ignored `.env` for eligible cloud chat. |
| `OLLAMA_BASE_URL`, `OLLAMA_MEDICAL_MODEL` | The endpoint defaults to `http://127.0.0.1:11434`. Set the exact installed model tag to enable medical inference and the local fallback when Groq is primary. The verified tag was `medgemma2:e4b`. |
| `DATABASE_PATH`, `KNOWLEDGE_DATA_PATH` | Default to `data/ezcare.sqlite3` and `data/assets`. Use a separate ignored database for tests and rehearsals. |
| `EZCARE_UI_PORT`, `EZCARE_API_PORT` | Default to `5180` and `8780`. Set both to distinct free ports for another local instance. |
| `EZCARE_LOCAL_DEVELOPMENT`, `LIVE_DISCOVERY` | Development sign-in defaults to off. Live public map discovery defaults to on. Use `LIVE_DISCOVERY=false` for cached map discovery and **Chat privacy** for local-only chat routing. |

For the optional local development accounts, set `EZCARE_LOCAL_DEVELOPMENT=true` in the ignored `.env` and run `.\.venv\Scripts\python.exe -m scripts.configure_local_accounts`. Enter the local passwords at the hidden prompts for `patient@ezcare.test` and `doctor@ezcare.test`. The setup stores password hashes in `data/local-account-hashes.json` and provisions the fictional care relationship. The flag defaults to off, and both accounts require a loopback connection. The legacy sample accounts keep their separately generated credentials in `data/demo-credentials.json`.

## Private knowledge assets

This checkout uses `data/assets`. Routine startup and operation require no sibling repositories. Large files and source-specific projections stay outside Git.

- For a clean clone, obtain the approved private export from the owner and place it at `data/ezcare-assets.zip` before first launch. The launcher installs it when `data/assets` is absent. The installer verifies the receipt, file sizes and SHA-256 fingerprints.
- For transfers, export the current verified Simple bundle. `scripts.setup_assets --from-core <core-path>` is a historical one-time importer for a workstation that still has the authorized original sources.
- Use `python -m scripts.setup_assets --verify` from the local virtual environment to verify an installation. Use `--export <private.zip>` to make an offline transfer for authorized workstations. Compare the ZIP digest with the sender through a trusted channel. The included receipt checks integrity within the selected export.
- A code-only checkout can start without a bundle. It includes reviewed reference cards for A1C and kidney-test terminology. Asset-based evidence, terminology and offline map search report unavailability until installation. The installation details and source terms are in [Migration notes](MIGRATION_NOTES.md).

## Inference and OCR

Set `GROQ_API_KEY` in the ignored `.env` for an authorized free-only Groq project. The configured general model is `openai/gpt-oss-20b`. Groq handles eligible general questions automatically, and the installed local model can answer during a provider outage. Medical explanations use verified references and the configured MedGemma. Urgent readings use immediate safety guidance. Private health questions, saved records and reports stay on the workstation.

Local chat uses an independently managed Ollama service. The launcher starts the web and API processes only. See [Model setup](MODEL_SETUP.md) for the optional installation, model selection and loopback endpoint.

Text PDFs use direct extraction. Printed scans and images use Tesseract with optional PaddleOCR for uncertain pages. Upload up to three attachments totaling 8 MiB, with at most six pages per PDF. The worker checks the document type, resizes large phone photos within a pixel budget and preserves originals. The approved bundle supports English and Hindi OCR. Restore the separately approved Tamil inference pack into `data/ocr-tamil` when needed. Handwritten entries require manual review. [Runtime asset restoration](docs/TRACK_B_FINAL_CLOSEOUT.md#runtime-and-research-recovery)

Image reports can use a second local model transcription. The comparison reports agreement with OCR values for manual review. Voice playback uses an installed browser or Windows voice. Dictation uses an installed browser recognition pack or the Windows speech recognizer where available. The transcript stays editable in the composer until the user sends it and uses local routing. [Multimodal and voice](docs/MULTIMODAL_AND_VOICE.md)

## Local workflows

- Guests can use general chat, medicine lookup, discovery, temporary reports and health tracking. Report files expire after one hour or when the guest session ends. To bring reviewed and pending guest reports and measurements into a new patient account, select the transfer consent box when registering.
- Patients can manage profiles and caregiver grants, track measurements and symptoms, review their timeline, search the registered doctor directory and confirm internal appointments. Select the record categories to share in each consultation. Profile exports and health-data erasure are on **Health timeline**.
- Doctors submit each revised professional profile with evidence. Under **Professional verification**, the operator can review it, request clarification, reject or approve the displayed revision. Local approval applies to the EzCare profile. Public directory credentials and demo credentials remain unverified.
- Doctors can view the authorized chart, compare report values with matching labels and units, and review private draft revisions. Patients can acknowledge approved items and record outcomes for scheduled follow-ups. The scheduler catches up on missed tasks on restart.
- The language selector covers English, Hindi and Tamil entry points. The Track B suite exercises multilingual appointment paraphrases and Tamil emergency guidance. Further translation and accessibility validation are listed in the [gap analysis](GAP_ANALYSIS.md).
- For an emergency in India, call **112**. [India's Emergency Response Support System](https://www.mha.gov.in/emergency-response-support-system-erss/)

## Local administration and recovery

For the connected fictional Track B journey, run `.\.venv\Scripts\python.exe -m scripts.seed_track_b` with `EZCARE_LOCAL_DEVELOPMENT=1`. Sign in as `patient1@ezcare.test` or `doctor1@ezcare.test` using the passwords in your ignored `data/track-b-credentials.json`. [Track B report](docs/TRACK_B_COMPLETION_REPORT.md)

Provision a local operator by running the command below from the repository directory. The script prompts for the password and stores a password hash. Sign in at the usual login page to use the admin workspace.

```powershell
.\.venv\Scripts\python.exe -m scripts.configure_admin --email owner@example.test
```

Use **Settings** to generate a one-time recovery code while signed in, or have the local administrator issue one under **Accounts**. Use the recovery link on the sign-in page. Codes expire after 24 hours and resetting a password revokes existing sessions.

To make a local SQLite backup and validate its checksum, run the first command below. Backups can contain the full database including original report bytes. Before restoring, stop the launcher and confirm using the second command. Restore creates a safety backup and signs users out.

```powershell
.\.venv\Scripts\python.exe -m scripts.backup_database --create before-update
.\.venv\Scripts\python.exe -m scripts.backup_database --restore before-update --confirm
```

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider backend/tests -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m scripts.evaluate --output data/evaluation.json
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --output data/v02-evaluation.json
```

Release verification passed 51 backend tests, eight frontend tests and the production build. Track B exercised all four roles in Edge, live Groq and MedGemma, and isolated restart and restore. Printed OCR scored 30/30 on the serial repeat and 26/30 alongside other CPU-heavy work. English speech accuracy, Hindi and Tamil speech assets, remaining translated copy, representative handwriting and clinical validation remain open. [V0.5 Track B closeout](docs/TRACK_B_FINAL_CLOSEOUT.md) · [Gap analysis](GAP_ANALYSIS.md)

## Track A

Track A is paused after the A1 dataset audit and feasibility review. Resume only after the owner authorizes the preflight in section 4, step 1 of the feasibility report. The proposed first experiment uses original synthetic text and confirmed zero-charge resources. The audit found zero medical records approved for training. [Exact resumption point](docs/TRACK_A_A1_FEASIBILITY.md#4-proposed-qlora-mechanics-experiment) · [A1 dataset audit](docs/TRACK_A_A1_DATASET_AUDIT.md)

The [dataset inventory](DATASET_INVENTORY.md), [Core retirement report](CORE_RETIREMENT_REPORT.md) and [historical reference index](docs/reference/core/INDEX.md) locate the private research archives, offline datasets, exact manifests and recovery commands.
