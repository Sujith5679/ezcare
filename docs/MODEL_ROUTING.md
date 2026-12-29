# Model routing

| Request | Execution path | Data boundary |
| --- | --- | --- |
| Emergency, permission check or conversation action | Deterministic policy and authorized application tools | No model call |
| Registry reads, bookings, report extraction and exact-version approval | Local services and SQLite, with separately confirmed writes | The workspace returns private cards only to the authorized session |
| General conversation and public tools | LangGraph calls the configured primary provider automatically. The Chat privacy page can keep eligible requests local. | Eligible general text, bounded shareable context and public tool status |
| General medical education, interaction evidence or clinical guideline references | Hybrid retrieval over the approved asset bundle. The local model writes an explanation grounded in the retrieved references for suitable requests. | Verified local excerpts and citations. The assistant can show the excerpts directly if the explanation is unavailable. |
| Private blood pressure, glucose and HbA1c questions | Fresh local explanations with sourced next steps. Potentially urgent readings trigger immediate safety guidance. | Private readings and follow-ups stay local. The transcript records only the topic for continuity. |
| Optional report highlights, private intake question selection, clinician chart line selection and flexible private read intent | Operator-managed Ollama model selected by the app. The model may choose from a bounded label or row list. | Data is sent only to the validated loopback endpoint. Rendered report and chart lines are selected from existing values. |
| Local model absent, unsupported output or timeout | The same authorized deterministic record tools and reference paths remain available | Private content does not fall back to Groq |

Keep `CHAT_PROVIDER=groq` and the existing key for general chat. Set `OLLAMA_MEDICAL_MODEL` to the exact model tag available at the operator-managed `OLLAMA_BASE_URL`. This workstation uses the installed `medgemma2:e4b` and a 30-second local call limit. Other installations use a 14-second default with a permitted range of 2 to 40 seconds. `CHAT_PROVIDER=ollama` supports a local-only primary model. The local medical selection path accepts only a bounded label or row selection from a direct model call.

Provider outputs cannot authorize a write or introduce a new record fact. Unexpected labels or row numbers produce deterministic results. Source excerpts supply verified attribution and exact text. Test results characterize observed software behavior and do not establish model superiority or clinical accuracy.
