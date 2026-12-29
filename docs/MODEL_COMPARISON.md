# V0.4.1 inference comparison

| Path | Intended work | Evidence and limits |
| --- | --- | --- |
| Configured Groq `openai/gpt-oss-20b` | General dialogue, eligible native public tools and bounded conversational context | The current configured service rejected access. The live application returned a freshly generated local fallback in 15.1 s. Earlier V0.4 live Groq results are retained in the verification report. |
| Installed Ollama `medgemma2:e4b` | Private intent proposals, source-bounded education, private reading explanations, authorized report and chart summaries | The installed 6.6 GB tag generated a cited HbA1c education response in 8.0 s and an authorized fictional report explanation in 29.9 s. One private blood-pressure probe returned sourced guidance without accepted generated interpretation. |
| Authorized local tools and fixed safeguards | Record writes, confirmation, emergency messages and approved evidence fallback | These use backend state and validation. Their outcomes do not depend on a model’s description. |

Track B compares model responsibilities and observed software behavior. It does not establish clinical quality or comparative medical accuracy. Each request gets a fresh answer. Ollama runs on demand. `OLLAMA_KEEP_ALIVE_SECONDS` controls residency of already loaded model weights and defaults to zero. This workstation uses 25 seconds of weight residency and a 40-second timeout per local medical call. A timed-out or invalid medical-model response can fall back to cited excerpts and authorized record views.

In a direct image-input check, MedGemma correctly named the colour and shape of a synthetic orange circle in 16.57 s. Medical report OCR still uses the existing local OCR pipeline. Clinical document vision remains unevaluated.
