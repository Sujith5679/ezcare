# Model setup

EzCare starts its own web and API services. Inference is a separate service. With `CHAT_PROVIDER=groq`, Groq handles eligible general questions automatically. Chat privacy can keep chat local. Set `GROQ_API_KEY` in the ignored `.env` and select a model available to the configured project. The default Groq model is `openai/gpt-oss-20b`. Set `OLLAMA_MEDICAL_MODEL` to your installed MedGemma tag for medical explanations and local generation. Local inference runs on demand. `OLLAMA_KEEP_ALIVE_SECONDS` defaults to zero and can retain previously loaded weights for up to 180 seconds. During a Groq outage the app can use the installed model. Verified evidence, record cards, terminology and OCR remain available when inference is unavailable.

## Manually managed Ollama on Windows

1. Review the Ollama Windows installation instructions and the specific MedGemma model terms. Install Ollama yourself when you want to enable local inference. [Windows instructions](https://docs.ollama.com/windows) · [Model catalogue](https://ollama.com/library/medgemma2) · [Google HAI-DEF terms](https://developers.google.com/health-ai-developer-foundations/terms)
2. Configure local-only operation in Ollama. For a manually started PowerShell session, set `$env:OLLAMA_NO_CLOUD='1'` before running `ollama serve`. If using the Windows background app, configure it and restart that app. Keep the service bound to loopback. [Ollama local configuration](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)
3. After reviewing the exact release and storage requirements, run `ollama pull medgemma2:e4b`. Use `ollama list` to confirm the installed name. This is a manual download performed by the operator. [Ollama quickstart](https://docs.ollama.com/quickstart)
4. Update the ignored EzCare `.env` and restart EzCare.

```dotenv
CHAT_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
CHAT_MODEL=medgemma2:e4b
OLLAMA_NATIVE_TOOLS=false
```

The endpoint accepts loopback HTTP, including a different loopback port. The model name must match the tag installed on the owner’s server. MedGemma uses a bounded CPU configuration and direct chat by default. Other Ollama models can opt into native tools after the model and adapter have passed the tool contract checks.

A stopped Ollama server produces an endpoint error in chat. A missing model produces an installed-model error. Either condition allows the rest of EzCare to start. Switching back to Groq requires `CHAT_PROVIDER=groq` and the desired Groq model name in `CHAT_MODEL`. The launcher supervises the web and API processes and the asset installer installs only the educational, geographic, terminology and document assets from legacy bundles.
