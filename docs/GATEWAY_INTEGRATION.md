# In-process EzCare Gateway

The application uses the existing EzCare Gateway repository and bundles `0.2.0rc2` for the V0.5.1 hardening candidate. The sections below document the setup and the earlier `0.2.0rc1` comparison. The current package, privacy hooks and fresh measurements are in the release readiness report. [Gateway repository](https://github.com/Sujith5679/ezcare-gateway) · [Frozen V0.5.0](https://github.com/Sujith5679/ezcare/tree/v0.5.0) · [V0.5.1 hardening results](V051_RELEASE_READINESS.md)

## Boundaries and routing

1. EzCare handles emergencies and validates the session, record scope, active profile and consent. It decides what data can enter inference. Patient memory, retrieval, OCR, database access, tool execution and exact-version clinician approvals remain in the backend.
2. LangGraph supplies the registered tool definitions or a structured response schema. Its calls go through `backend/providers/chat.py`, which selects a Gateway task and marks private requests local-only. `conversation` uses eligible general Groq chat and public tools by default. `medical`, `planning`, `intent`, `evidence`, `chart`, `vision` and `local_conversation` are private.
3. The Gateway owns the Ollama and Groq transports, capability checks, model allowlists, healthcare profile, budgets, deadlines, retries, rate and concurrency limits, circuit state and sanitized metrics. It validates the full result before the app sees text or tool proposals. Ollama’s native stream and bounded Groq responses stay inside the package. The frontend receives activity and then a validated reply. Cancellation propagates to the transport.
4. LangGraph chooses whether to execute a validated tool proposal. The same application services recheck authorization, consent and argument constraints. Private chart material and local-only history stay on-device. The default application fallback starts a separate local call with its permitted on-device context. A private inference failure stays private.

The Gateway package also retains the earlier structured API for independent consumers. The healthcare policy is opt-in at the package level. Its checks reduce accidental disclosure, unsupported clinical claims and scope bypass attempts. Independent adversarial and clinical validation remain necessary.

## Setup and policy

Run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1` as usual. The launcher installs the bundled wheel and its pinned dependencies from [the Gateway requirements](../vendor/requirements-gateway.txt). It uses a separate stamp for the wheel, so upgrading the Gateway does not refresh the existing application dependency set. Only the existing Python API and Vite processes are started. Ollama remains independently managed and listens on loopback.

Use the installed `OLLAMA_MEDICAL_MODEL` tag and `OLLAMA_BASE_URL` in the ignored `.env`. The verified local tag is `medgemma2:e4b`. General cloud requests use `CHAT_PROVIDER=groq`, `CHAT_MODEL=openai/gpt-oss-20b` and an authorized free-only `GROQ_API_KEY`. An Ollama general model can use `CHAT_PROVIDER=ollama` with the installed tag, and native tools only when the model supports them. Setting the fictional demo flag disables Groq. Local-only settings continue to apply before each public tool round.

An optional `EZCARE_GATEWAY_POLICY` path selects a JSON policy file inside the owner's local workspace. The following example limits inference and selects a lower planning deadline using the configured medical model.

```json
{
  "groq_allowlist": ["openai/gpt-oss-20b"],
  "limits": {
    "per_actor_minute": 36,
    "per_provider_minute": 72,
    "global_concurrency": 6,
    "provider_concurrency": 3,
    "circuit_failures": 3,
    "circuit_seconds": 20
  },
  "routes": {
    "planning": {"models": ["medical"], "timeout_seconds": 20, "max_retries": 0}
  }
}
```

`models` can override the `general` and `medical` entries or register a named model with its provider, model ID, capabilities, context size and token budgets. `routes` can use those names per task. The defaults use registered aliases derived from the environment. Future locally installed checkpoints can replace the medical tag or be routed by task through this policy. Gateways reject cloud aliases on private-only routes. Owner review is still required before selecting another Groq model, and the package cannot confirm provider billing plans.

Administrators can query `GET /api/admin/inference/health` for in-process counters. `?probe=true` performs bounded provider catalogue checks and reports only configured IDs. Ordinary status reads cause no provider checks. Latency and reported token use appear at INFO level on the `ezcare_gateway.chat_gateway` logger. Counters and limits reset on restart. Current token budgets use estimates.

## Historical verification for 0.2.0rc1

The Gateway wheel contains 15 Python source files, package metadata and its Apache-2.0 license. Its SHA-256 is `c11080f410913a311299f76cefb178eda1963923b3f52c84e6fb4b2c21180f91`. Build the wheel in the Gateway project with `python -m pip wheel --no-deps --no-build-isolation --wheel-dir <output> .` using the pinned build environment. The workstation build used `SOURCE_DATE_EPOCH=1798675200` and verified the package from its installed wheel in EzCare.

```powershell
.\.venv\Scripts\python.exe -m pip install -r vendor/requirements-gateway.txt
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider backend/tests -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
New-Item -ItemType Directory -Force data/audit/gateway-v050 | Out-Null
git archive --format=zip --output=data/audit/gateway-v050-frozen.zip v0.5.0
Expand-Archive -LiteralPath data/audit/gateway-v050-frozen.zip -DestinationPath data/audit/gateway-v050 -Force
.\.venv\Scripts\python.exe -m scripts.evaluate_gateway --baseline data/audit/gateway-v050 --output data/audit/gateway-comparison.json --samples 3 --live-groq
```

The last command sends public and fictional prompts only. Use the live flag with the authorized free key. Each checkout uses its own throwaway SQLite database, with the installed Ollama runtime and existing evidence assets shared. No benchmark writes to the ordinary app or fictional clinic database.

| Synthetic sample | V0.5.0 | Gateway candidate |
| --- | ---: | ---: |
| Emergency, median of three | 12.9 ms | 18.4 ms |
| Private reading, median of three | 11.26 s | 11.84 s |
| Public Groq conversation, median of three | 484.2 ms | 521.1 ms |
| Groq terminology and medication tool chain, one run | 1,559.3 ms | 1,511.2 ms |

Both versions returned deterministic emergency guidance, local medical explanations with two references, a general Groq answer and the two authorized native tool results. The fixed checkout order and small sample include model warm-up, local service variation and network variation. These timings cannot isolate Gateway overhead.

The Gateway package passed 107 tests. EzCare passed 60 backend tests, eight frontend tests and the production build. The suites cover outages, HTTP 429 responses, timeouts, cancellation, malformed outputs, unauthorized tool names, schema violations, prompt injection, privacy routing, provider health authorization and the absence of direct provider transports in the backend. The standalone demo launcher and final Edge run `data/browser-checks/run-FwDEkn` passed. Live catalogue checks found both configured model IDs. The administrator-only application probe exposed only the local model in the fictional clinic.

An end-to-end NDJSON disconnect retired the active Ollama request and saved no unfinished turn. A separate private request to an unreachable loopback Ollama address returned an actionable error, with zero Groq attempts. Synthetic receipts are in the ignored `data/audit/gateway-*.json` files.

| Frozen engineering benchmark | V0.5.0 | Gateway candidate |
| --- | ---: | ---: |
| Intent recognition | 34/34 | 34/34 |
| Printed OCR, serial | 30/30 | 30/30 |
| Retrieval precision@3 | 0.5667 | 0.5667 |
| Retrieval recall@3 | 0.80 | 0.80 |
| Citation integrity | 22/22 | 22/22 |

The Gateway candidate reran the unchanged inputs. The printed run returned zero false rows. V0.5.0’s 26/30 result under overlapping load remains a separate historical observation.

## Remaining limits

- There is one application process and process-local admission control. Multi-process coordination, sustained-load and capacity benchmarking remain unverified.
- The browser streams activity, followed by an entire validated result. It does not expose raw model token streams.
- Healthcare filters are heuristic. Representative multilingual, prompt injection, medical grounding, vision and clinical evaluation remain open. Track A remains paused after A1.
- The candidate wheel is prepared locally for owner review. Hosted CI and an official Gateway package release remain separate approval steps.
