# EzCare Simple verification

| Area | Observed results |
| --- | --- |
| Python application | Three focused integration tests passed. They exercise registration, account and conversation isolation, cross-origin denial, consent revocation, an emergency interrupt, provider configuration errors, actual OCR, original file access, and exact RxNorm and LOINC lookup. |
| Browser | Microsoft Edge passed the landing page, both demo logins, the assistant’s expandable citation links, report upload and review, cached discovery, and a 390-pixel mobile layout without horizontal overflow. |
| Frontend and environment | TypeScript and the Vite production build passed. The launcher installed and then reused dependencies. Python dependency consistency passed. |
| Groq | Live GPT-OSS 20B completed a direct prompt and a fictional follow-up with the correct contextual name. A native hospital tool returned live mapped listings. A native medical knowledge tool returned three local citations after BGE-small retrieval and MiniLM reranking. The Groq key was present in the test process only. |
| Ollama | Local Ollama returned a real direct response from `medgemma2:e4b` on the retained CPU weights. MedGemma used direct chat mode. A separate Ollama model with native tool calling was not part of the check. |
| Public discovery | Direct live OpenStreetMap searches returned 12 map entries each in Delhi and Bengaluru. The final Delhi check returned 12 live hospital/clinic entries and 12 live doctor-practice entries. The government listing attempt used the verified four-entry institutional snapshot when the live request did not pass the public fetch checks. An explicitly offline search returned cached listings and verified destination directions. |
| Documents | The API extracted typed PDF text, ran Tesseract on a scanned PDF and a PNG report, and preserved the original numeric value after a separate correction. The assistant’s OCR tool ran on the signed-in patient’s document only. |
| Ingestion | A private synthetic fixture was encoded once in a disposable directory, retrieved with a valid source span, and skipped on a repeated ingest. The source archives were accessed in read-only mode. |
| Real restart and shutdown | A browser-created conversation retained its three citations across a complete launcher stop and restart. A browser-reviewed report and its original upload also remained available after signing back in. Ctrl+C completed FastAPI shutdown and both service ports closed. SQLite’s integrity check returned `ok`. |

## Remaining scope

- Handwriting accuracy, representative clinical OCR, clinical correctness, and medical applicability remain unvalidated.
- PaddleOCR and automated NMC verification are deferred. The medication and terminology feature uses the existing exact-match subset. Doctor listings show publicly mapped practices with unverified credentials.
- The database has demonstrative follow-ups and appointments. Clinical care actions, booking, prescription release, publishing and model training are outside this local experiment.
- The application verifies and displays an educational subset. Other Core experiments and staging generations are outside its read surface.
- The Groq service needs a free-only configuration from the owner for everyday use. The live verification used the existing workstation credential without writing it into Simple.
