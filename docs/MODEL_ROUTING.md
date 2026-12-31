# Model routing

| Request | Execution path | Data boundary |
| --- | --- | --- |
| Emergency, permission check or conversation action | Deterministic policy and authorized application tools | No model call |
| Registry reads, bookings, report extraction and exact-version approval | Local services and SQLite, with separately confirmed writes | The workspace returns private cards only to the authorized session |
| General conversation and public tools | LangGraph sends the permitted conversation and tool proposals through the Gateway’s configured public route. | The API honors local-only settings before each online round. Private turns and on-device-only context stay local. |
| Current public research | Europe PMC query using recognized public topics and date or publication-type filters. | Only controlled public topic terms and search filters leave the app. Bibliographic records stay separate from local medical evidence. |
| General medical education, interaction evidence or clinical guideline references | Hybrid retrieval over the approved asset bundle. For education, the local model can select relevant reference statements by index or signal insufficient evidence. | The application only displays literal statements retrieved from verified local excerpts, with their citation. |
| Private blood pressure, glucose and HbA1c questions | Fresh local explanations with sourced next steps. Potentially urgent readings trigger immediate safety guidance. | Private readings and follow-ups stay local. The transcript records only the topic for continuity. |
| Ambiguous workspace intent, authorized report explanations and private clinician drafts | Operator-managed MedGemma proposes bounded workflow labels or synthesizes over verified, authorized context. | Only the loopback provider sees private input. The server checks plan scope and rechecks report and chart snapshots after generation. |
| Local model absent, unsupported output or timeout | The same authorized deterministic record tools and reference paths remain available | Private content does not fall back to Groq |

Keep `CHAT_PROVIDER=groq` with an authorized key for general chat. Set `OLLAMA_MEDICAL_MODEL` to the exact model tag at the loopback `OLLAMA_BASE_URL`. This workstation uses `medgemma2:e4b`. Local calls can be configured from 2 to 40 seconds. `OLLAMA_KEEP_ALIVE_SECONDS` can reuse recently loaded weights for up to 180 seconds. Replies are generated per request. A Groq failure can fall back to fresh local generation for eligible conversation.

The bundled Gateway supplies per-task routing, model and capability registration, limits and sanitized metrics. [Configuration, contract and measured baseline](GATEWAY_INTEGRATION.md)

The stream reports the active tool, retrieval path or provider. Validated messages and action cards arrive together. Cancelling text generation stops in-flight inference. Confirmation receipts remain authoritative for writes.

Provider outputs cannot authorize a write or introduce a new record fact. Unexpected labels or row numbers produce deterministic results. Source excerpts supply verified attribution and exact text. Test results characterize observed software behavior and do not establish model superiority or clinical accuracy.
