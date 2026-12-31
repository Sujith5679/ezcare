# EzCare V0.5.1 release readiness

V0.5.1 is an owner-review candidate for the standalone, loopback-only fictional healthcare PoC. Clinical safety, extraction accuracy on representative reports and production security require separate validation. Public EzCare `main` was `f3ad95f4fa77dd34a382db4e991388aba41024b0` at inspection and published Gateway `main` was `2b909dd4770042a90118054a1908a1ede1f1d14b`. The frozen `v0.5.0` release resolves to `0587c39f6e82fd31b29971b24ebf5436d8ac77e1`. The application database and existing local records were left in place. [Frozen release](https://github.com/Sujith5679/ezcare/tree/v0.5.0) · [App baseline](https://github.com/Sujith5679/ezcare/tree/f3ad95f4fa77dd34a382db4e991388aba41024b0) · [Gateway baseline](https://github.com/Sujith5679/ezcare-gateway/tree/2b909dd4770042a90118054a1908a1ede1f1d14b)

## Resolved engineering issues

| Area | Confirmed issue or improved boundary | Main files |
| --- | --- | --- |
| Document extraction | Sterling uploads succeeded with Windows pypdf 7.4.2. A missing abbreviated interval header and dense-column assignment produced zero rows. Hidden rotated-glyph omissions gave falsely complete status. Structured candidates now retain available fields and their original spans. Narrow structural recovery, actionable errors, page progress, cancellation and worker limits preserve usable results. The originally reported upload error did not recur. | `backend/services/documents/analysis.py`, `contracts.py`, `limits.py`, `ocr.py`, `pipeline.py`, `resources.py`, `static_forms.py`, `worker.py`, `backend/api/reports.py`, `frontend/src/pages/Reports.tsx`, `frontend/src/services/api.ts`, `scripts/verify_private_pdf.py` |
| Contextual reports | Authorized report questions now support printed-range arithmetic, a named parameter, recorded changes over time and comparisons between reviewed reports with matching units. Optional local explanations and relevant verified reference cards remain visibly separate from literal fields. Access is checked again before returning a model explanation. | `backend/agents/care_chat.py`, `backend/api/care.py`, `backend/api/chat.py`, `backend/services/documents/review.py` |
| Application egress and local inference | Backend rechecks historical content, current privacy, public lookup eligibility and provider consent. The Gateway sees minimized private inputs. External discovery uses fixed provider endpoints and sends public city-centre coordinates, not caller GPS. Agentic public tool results are bounded. | `backend/services/privacy.py`, `backend/providers/chat.py`, `backend/api/chat.py`, `backend/services/discovery/natural.py`, `search.py`, `backend/tools/assistant.py`, `backend/config.py` |
| Application hardening and lifecycle | Input validation responses avoid reflecting submitted values. Document downloads have defensive response headers. Report deletion invalidates stale chat contexts and attachment retry receipts. Backup restore validates integrity and rejects a demo/ordinary database mismatch. Retrieval encoders load verified local assets through the supported architecture and Safetensors. | `backend/main.py`, `backend/database.py`, `backend/api/reports.py`, `backend/rag/retrieval.py`, `scripts/backup_database.py` |
| Gateway release candidate | Local identifier recognizers, healthcare payload checks and a caller authorization hook protect public attempts, including retries. The existing Gateway source, one bundled wheel and the contract ship together for review. | Gateway `pyproject.toml`, `privacy.py`, `healthcare.py`, `chat_gateway.py`, `tests/test_privacy.py`, `docs/CHAT_CONTRACT.md`; app `vendor/requirements-gateway.txt` and wheel |
| Verification | Frozen fixtures remain in place. Nine application checks cover structured lab fields, PDF recovery, captured provider and directory payloads, replay and deletions, report follow-ups, worker cancellation and backups. Edge adds a deterministic guest emergency before the existing connected patient, doctor and administrator journey. | `backend/tests/test_final_hardening.py`, `scripts/browser-smoke.mjs`, `scripts/evaluate_gateway.py` |

The Sterling sample returned 94 candidates on 18 of 19 partial pages. An independent PDFium text pass matched the name in 90/94, result in 63/67, unit in 54/58 and reference interval in 73/86 populated fields. It confirmed all four fields on the same line for 45/49 complete-looking rows. Review the unmatched and missing fields against the original. Full adjudicated field accuracy and false detection remain unknown. [Detailed Sterling and fictional-panel results](V051_DOCUMENT_RELIABILITY.md)

## Privacy and security verification

- Captured synthetic Ollama traffic contained field placeholders and preserved `12.8 g/dL`. The same canary name, ID and obfuscated contact did not leave in the captured Groq request. Injecting patient-specific material into previously shareable history moved the following request to Ollama. The controlled discovery run emitted one public-city request. Device coordinates, an identifier-bearing query and a revoked session produced no further requests.
- Gateway tests exercised provider outages, HTTP 429, timeouts, rate and concurrency limits, circuit behavior, guarded streaming and cancellation, direct injection, malformed outputs, tool schema validation, and revocation before a cloud retry. Backend tests exercised invalid clinical and tool actions, consent, cross-account and caregiver scope, deleted report context, guest expiration, cancellation and validated citations. The production transport audit located model adapter construction in `backend/providers/chat.py`. LangGraph, report vision, intent and clinical services delegate there. It found no alternate application LLM transport.
- The ordinary restore test recreated a fictional report from a verified snapshot after starting the app again and deleting the active copy. The restored original matched byte for byte, the old session was rejected, and the safety backup checksum existed. A separate test rejected cross-environment restore. The existing browser journey exercised approved draft release and patient acknowledgement using the separate fictional clinic.
- The npm development and production audits returned zero advisories at inspection. An OSV query of 84 installed Python distributions returned identifiers for Pillow 13.0.0, Torch 2.10.0+cpu and Transformers 4.57.6. The query returned one Pillow ID, two Torch IDs and 12 Transformers IDs, including possible aliases. Dependency versions are unchanged. Constraining the exercised retrieval encoder path reduces exposure and leaves the dependency advisories open. [OSV batch advisories](https://google.github.io/osv.dev/post-v1-querybatch/) · [Pillow advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) · [Torch advisory](https://github.com/advisories/GHSA-rrmf-rvhw-rf47) · [Transformers advisory example](https://github.com/advisories/GHSA-29pf-2h5f-8g72)

The deployed trust assumptions, session and storage controls, least-privilege boundaries, privacy data flow, deletion scope, recognized languages and unsupported identifier patterns are documented separately. [Privacy and threat model](PRIVACY_AND_THREAT_MODEL.md)

## Live Gateway comparison

The same fictional workstation probes sent only the public welcome-line and public terminology/medication lookup to Groq. The private blood-pressure request used Ollama MedGemma and returned two citations for every measured response. The two-tool Groq round returned both registered results in each candidate. All 14 requests returned HTTP 200. The emergency responses identified a deterministic intervention without a provider.

| Synthetic path | V0.5.0 historical | `0.2.0rc1` fresh rerun | `0.2.0rc2` candidate |
| --- | ---: | ---: | ---: |
| Emergency | 12.9 ms | 30.9 ms | 36.4 ms |
| Private medical reading | 11.26 s | 21.04 s | 13.54 s |
| Public welcome line | 484.2 ms | 694.8 ms | 616.5 ms |
| Groq native terminology and medication chain | 1,559.3 ms | 1,828.2 ms | 1,643.4 ms |

Fresh measurements are medians of two requests per path, except the single two-tool request per candidate. V0.5.0 used three requests per path and one chain in an earlier session. These are local end-to-end timings with fixed test order and uncontrolled model warm-up and network conditions. [Historical comparison method](GATEWAY_INTEGRATION.md#historical-verification-for-020rc1)

## Gateway source and package

- Candidate wheel `ezcare_gateway-0.2.0rc2-py3-none-any.whl` SHA-256 `303c777f35fffb7eeaa42c644a8946be20ef93894e27c4729757e22898b1cfc3`.
- Candidate source archive `ezcare_gateway-0.2.0rc2.tar.gz` SHA-256 `6eae8d84f61b10eaa8fa3ec81a35efd5db411d7fb44939e9cdd0abd45cc`. The local source archive is under the app's ignored `data/audit/v051-hardening/wheel-repeat` folder.
- The two wheels built with the same source and timestamp match byte for byte. All 16 wheel modules match the local Gateway worktree and source archive. The wheel metadata declares `0.2.0rc2` and carries the Gateway Apache-2.0 license. The installed package in a separate code-only app directory matches all 16 wheel modules.
- The ordinary launcher installed the wheel into the standalone app directory and retrieved the frontend lockfile dependencies from npm's offline cache. The isolated browser clinic used the approved existing knowledge bundle and reused preinstalled pinned base Python libraries. It did not import from the independent Gateway source checkout. A full clean-machine base install and hosted CI remain pending.
- The original Gateway API remains available alongside the chat contract. The application retains patient records, evidence, tool execution and clinical authorization. The Gateway owns transport, provider rate and concurrency limits, model capability and privacy routing, retries, deadlines, validated outputs and metadata-only metrics. [Gateway integration and settings](GATEWAY_INTEGRATION.md)

## Reproduce

Use Windows x64 Python 3.13 and Node 24.15 LTS or Node 26 or newer. Run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1` from the app checkout. For a fictional clinic with its own database, run `start-demo.ps1` with the same PowerShell flags. On a clean checkout, restore the owner-approved asset ZIP to `data/ezcare-assets.zip` or use an explicitly approved existing `KNOWLEDGE_DATA_PATH`. Keep all local credentials in the ignored `.env`. Ollama runs independently on loopback, and optional Groq calls require an authorized free key. [Startup and environment](../README.md) · [Asset recovery](../MIGRATION_NOTES.md)

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider backend/tests
.\.venv\Scripts\python.exe -m pip check
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
New-Item -ItemType Directory -Force data/audit | Out-Null
.\.venv\Scripts\python.exe -m scripts.evaluate_v042 --live --output data/audit/frozen-intents.json
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --only rag --output data/audit/frozen-rag.json
.\.venv\Scripts\python.exe -m scripts.evaluate_v02 --only ocr --output data/audit/frozen-ocr.json
```

From the Gateway checkout run `python -m pytest -q -p no:cacheprovider` and `python -m ruff check --no-cache`. For package comparison, archive the previous app baseline `f3ad95f` into an ignored directory, keep its original vendored rc1 wheel, and pass those paths as `--baseline` and `--baseline-gateway-wheel` to `scripts.evaluate_gateway`. For the four-role Edge run, start the separate demo and set `EZCARE_V051_BROWSER=1`, `EZCARE_UI_PORT` to the demo UI port and `EZCARE_SMOKE_OCR` to the 50-page mixed fictional fixture before running `node scripts/browser-smoke.mjs`. [Browser fixtures and isolation](V051_REFINEMENT_REPORT.md)

## Remaining gates

- Independent representative clinical and privacy evaluation, manually adjudicated Sterling fields, a Windows reproduction of the historical generic upload failure, representative multilingual documents, handwriting and broader phone-photo coverage.
- Sustained worker contention, cross-process capacity, physical microphone and speech quality, complete English, Hindi and Tamil interface and accessibility coverage. Track B recorded 26/30 printed rows under overlapping load and 1/3 exact synthesized English phrases. Those historical limitations remain open. [Track B evidence](TRACK_B_FINAL_CLOSEOUT.md)
- Workstation and backup encryption, role MFA, dependency advisories and OS-level isolation remain outside verified protections. Deterministic identifier recognition and healthcare filters need broader review. No remote MCP workflow is presently shipped or verified.
- Hosted Gateway packaging review and release approval. Both candidate worktrees and matching package artifacts are ready for local owner review. Track A remains paused after A1. It can resume only after the owner authorizes the synthetic mechanics experiment and completes the zero-cost and private-storage preflight. [Track A resumption point](TRACK_A_A1_FEASIBILITY.md#4-proposed-qlora-mechanics-experiment)
