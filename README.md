# EzCare Simple

EzCare Simple runs on a Windows workstation with its own SQLite database and local web interface. Use fictional personal and medical records. The assistant provides general education, sourced reference excerpts and read-only care discovery.

## Start

Install 64-bit Python 3.13 and Node 24.15 LTS or Node 26+. Run the launcher from this directory.

```powershell
.\start.ps1
```

The launcher creates its own virtual environment, installs Python and frontend dependencies, initializes SQLite, seeds the demo accounts, starts FastAPI and Vite, and opens [the website](http://127.0.0.1:5180). Press Ctrl+C in the same terminal to stop both services. Vite uses port 5180 and FastAPI uses 8780. Pass `-NoBrowser` for a headless session.

The app starts without an inference key. Local evidence, terminology, the map directory, reports, dashboards, and emergency guidance remain available.

## Demo sign-in

The launcher generates separate random passwords for `patient2@ezcare.test` and `doctor2@ezcare.test`. Open `data/demo-credentials.json` locally to retrieve them. The launcher prints the file path. The file, database, and uploaded content are ignored by Git. Only the two demo accounts have sample data. Ordinary patient and doctor registrations begin with empty dashboards.

## Chat providers

Copy `.env.example` to `.env` in this directory. Add a key from a free-only Groq project to `GROQ_API_KEY` and restart. The default is `openai/gpt-oss-20b`. The app uses the official Groq endpoint, with bounded calls and no provider fallback. Enable the sharing checkbox in the assistant to send general chat text to Groq. Keep names, identifiers, and private details out of the composer. [Groq local tool calling](https://console.groq.com/docs/tool-use/local-tool-calling)

Use these settings with a local-only Ollama instance that already has MedGemma 2 installed.

```dotenv
CHAT_PROVIDER=ollama
CHAT_MODEL=medgemma2:e4b
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_NATIVE_TOOLS=false
```

The MedGemma setting uses direct local inference. Use the local evidence and record modes for tool workflows, or explicitly enable native tools for a model that supports them. Run Ollama with cloud features disabled. Review the weights’ terms before acquiring or using them. The app does not pull models. [Ollama tool calling](https://docs.ollama.com/capabilities/tool-calling) · [Health AI developer foundation terms](https://developers.google.com/health-ai-developer-foundations/terms)

## Local data

`KNOWLEDGE_DATA_PATH` defaults to the sibling `../ezcare core` directory. This is a read-only asset root containing `data/` and `local-data/`. `DATABASE_PATH` defaults to `data/ezcare.sqlite3` inside Simple. Set `OSM_DIRECTORY_PATH` or `TESSERACT_PATH` if the existing assets are in a different location. The app displays availability errors for missing assets. See [Migration notes](MIGRATION_NOTES.md) for exact paths and included source scopes.

The **Local evidence**, **Medication name or RxCUI**, and **Laboratory name or LOINC code** modes work without a provider. The medication projection covers a limited set of exact identities. Use **Find care** for location, radius and specialty filters. Public-city searches can use the OpenStreetMap France Overpass endpoint, subject to its usage policy. Custom coordinates use the cached India directory. Results show their source and mapped practices have unverified credentials. [Overpass France usage policy](https://wiki.openstreetmap.org/wiki/Servers/overpass.openstreetmap.fr) · [OpenStreetMap attribution and licence](https://www.openstreetmap.org/copyright)

Enable local record consent in a patient account to upload PDF, PNG and JPEG files. Use printed fictional reports up to 4 MiB and up to three PDF pages. Check all extracted fields against the original, then save corrections. Original values and engine scores stay available. Handwriting is unverified.

## Check locally

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
npm.cmd --prefix frontend run build
```

To run the optional public network checks after configuring your provider, run `.venv\Scripts\python.exe -m scripts.verify_live`. The local integration tests use disposable SQLite data, synthetic image generation and actual Tesseract extraction. [Verification and remaining limits](STATUS.md)
