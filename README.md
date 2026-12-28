# EzCare Simple

EzCare Simple is a local, fictional-data healthcare PoC. It runs a React interface and FastAPI backend with its own SQLite database, approved reference assets and optional local AI models.

## Start

Use 64-bit Python 3.13 and Node 24.15 LTS or Node 26+. Run this command from the repository.

```powershell
.\start.ps1
```

The launcher installs pinned Python and frontend dependencies on first use, installs a supplied private asset ZIP if present, and opens [EzCare Simple](http://127.0.0.1:5180). FastAPI listens on port 8780. Press Ctrl+C to stop the services started by the launcher. Use `-NoBrowser` to start without opening a browser.

If Windows blocks execution of the script for the current process, run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1`. If a port is occupied, set `EZCARE_UI_PORT` and `EZCARE_API_PORT` to two available loopback ports before running the launcher.

For the optional local development accounts, set `EZCARE_LOCAL_DEVELOPMENT=true` in the ignored `.env` and run `.\.venv\Scripts\python.exe -m scripts.configure_local_accounts`. Enter the local passwords at the hidden prompts for `patient@ezcare.test` and `doctor@ezcare.test`. The setup stores password hashes in `data/local-account-hashes.json` and provisions the fictional care relationship. The flag defaults to off, and both accounts require a loopback connection. The legacy sample accounts keep their separately generated credentials in `data/demo-credentials.json`.

## Private knowledge assets

This checkout uses `data/assets`. Routine startup and operation require no sibling repositories. Large files and source-specific projections stay outside Git.

- For a clean clone, put an authorized export at `data/ezcare-assets.zip` and run the launcher. The installer verifies the receipt, file sizes and SHA-256 fingerprints.
- On a workstation that already owns the approved Core snapshots, prepare an asset bundle with `.venv\Scripts\python.exe -m scripts.setup_assets --from-core <core-path>`. Add `--include-medgemma` to copy the pinned local CPU Ollama runtime and MedGemma model. This is an optional one-time import.
- Use `python -m scripts.setup_assets --verify` from the local virtual environment to verify an installation. Use `--export <private.zip>` to make an offline transfer for authorized workstations. Compare the ZIP digest with the sender through a trusted channel. The included receipt checks integrity within the selected export.
- A code-only checkout can start without a bundle. It includes reviewed reference cards for A1C and kidney-test terminology. Asset-based evidence, terminology and offline map search report unavailability until installation. The installation details and source terms are in [Migration notes](MIGRATION_NOTES.md).

## Inference and OCR

Set `GROQ_API_KEY` in the ignored `.env` for an authorized free-only Groq project. The default model is `openai/gpt-oss-20b`. General chat uses native tools selectively after the sharing checkbox is enabled. Saved records, reports and restricted reference text stay on the workstation.

For MedGemma, set `CHAT_PROVIDER=ollama`, `CHAT_MODEL=medgemma2:e4b` and keep `OLLAMA_BASE_URL=http://127.0.0.1:11434`. The launcher starts the included CPU runtime when an existing loopback Ollama service is unavailable. It disables cloud features and uses the copied weights. Alternatively use an independently installed, local-only Ollama with that model already available. Check the model terms before transferring weights. [Ollama local-only configuration](https://docs.ollama.com/faq) · [Health AI developer foundation terms](https://developers.google.com/health-ai-developer-foundations/terms)

Text PDFs use direct extraction. Printed scans and images use Tesseract with optional PaddleOCR for uncertain pages. Run `scripts\setup_paddle.ps1` once after installing the asset bundle to enable PaddleOCR. Its recognizer is reused across selected pages of the same document. The app supports PDFs up to six pages and 4 MiB. Review uncertain text, units and source locations before saving corrections.

## Local workflows

- Guests can use general health chat, medication lookup, care discovery, temporary reports and optional measurement tracking. Files expire after one hour or on session exit. Temporary measurements expire with the guest session. Registration starts a separate workspace.
- Patients can manage their own and family profiles, allergies, medications, health observations, symptom intake, consultations, appointments, notifications, and reminders. Sharing is granted per consultation and record category. A caregiver sees only the profile covered by the grant.
- Doctors enter their qualifications and registration details in **Professional profile**. The local owner can check the evidence and record a review for the current version using `.venv\Scripts\python.exe -m scripts.review_doctor --email <email> --revision <number> --decision verified --reference <review-reference>`. Use `rejected` to record a rejection. Demonstration accounts are visibly fictional.
- The registered doctor can view the shared chart and original reports, publish availability and review exact draft versions. In-app appointments and reminders stay in EzCare. Patients only receive approved drafts and can confirm that they read them. The local Ollama model can select existing chart lines or fixed symptom-intake questions for review. The application controls emergency escalation.
- For an emergency in India, call **112**. [India's Emergency Response Support System](https://www.mha.gov.in/emergency-response-support-system-erss/)

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider backend/tests -q
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m scripts.evaluate --output data/evaluation.json
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --output data/v02-evaluation.json
```

Use `scripts/browser-smoke.mjs` with the running local app. Use `scripts.verify_live` to check configured remote inference and public directory calls. Results and remaining scope are in [Status](STATUS.md) and [Roadmap](ROADMAP.md).
