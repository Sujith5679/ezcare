# EzCare V0.6.4 P3 integration and hardening

P3 prepares a standalone, fictional-data research PoC for owner review. P4, use of the 50 reserved cases and Track A require a separate owner decision. Clinical safety, accuracy, usability and deployment readiness require independent review. The V0.5.0 tag and published evaluations remain available as historical evidence.

## Application changes

- Medication identity, an administered dose and the time of an administered dose have separate records. A named option, ongoing medication, question, negation or hypothetical event cannot by itself ground a timing or quantity question. The application validates a proposed question against a literal consumption event and binds the answer to the relevant pending question. The model supplies candidate facts and the backend verifies their spans.
- The application compares the meaning of recent questions using normalized clinical wording and a small number of question forms. This collapses common paraphrases of the same medicine-exposure or broad symptom question and retains distinct warning-sign checks. A duration correction can replace a time fact while retaining the symptom, independent negatives and their source turns. Caregiver changes still clear incompatible episode context.
- The local structured prompt is shorter. A clinical turn continues to use one private schema-bound Gateway invocation with its bounded retry policy, and the app retrieves evidence when a proposal warrants a check. The same token limits, local admission, and Gateway safety and privacy checks apply. A local timeout or provider outage now produces an explicit localized fallback message. The stream drains its cancelled wait task and checks for disconnect before storing an ordinary response.
- Deterministic emergency and critical-laboratory handling precede inference. Consent, record ownership, the route to local MedGemma for private clinical content, and clinician release approval remain enforced by the application and Gateway. The absolute clinical rules and lab thresholds remain experimental pending independent clinical approval.

```mermaid
flowchart LR
    Chat[Chat or workspace] --> Gate[Backend session and consent]
    Gate --> Safety[Deterministic emergency and laboratory safety]
    Safety -->|Escalation required| Urgent[Immediate local guidance]
    Safety -->|Ordinary clinical turn| State[Subject and longitudinal observations]
    State --> Gateway[EzCare Gateway]
    Gateway --> Ollama[Private MedGemma on Ollama]
    Ollama --> Gateway
    Gateway --> Check[Literal facts and question verification]
    Check --> Evidence[Optional local evidence verification]
    Evidence --> Release[Authorized final response]
    Gate -->|Eligible public request| Public[Gateway public route]
    Public --> Groq[Configured Groq provider]
```

## Verification scope

The final source passed 147 backend tests, 8 frontend tests, and 122 Gateway tests. The production build and `pip check` passed. All three production-build Edge journeys and 13 isolated application integration and security-boundary checks passed. Earlier publication packages also passed their archived checksum and content verifiers.

The P3 package records the test counts, paired phase timings, original fictional turns, actual browser receipts, and source and dependency pins. Phase measurements use the terminal Ollama stream counters for model loading, prompt processing and generation. The wrapper measures retrieval, Gateway validation and post-evidence reply construction separately. One serial run per source provides a same-model, same-deadline comparison. Exact answers and load time can vary across repetitions. [Evaluation and reproduction](../../evaluations/v0.6/p3-integration/README.md)

The cold reply went from 35.16 s to 23.53 s and the five-turn warm median went from 19.26 s to 16.15 s. Model loading accounted for 18.85 s and 12.90 s of the cold replies, respectively. Median input dropped from 233 to 181.5 tokens, with six accepted local calls on both runs. The candidate's loaded model occupied 5.53 GiB in Ollama's runtime report with zero GPU memory. This is a model allocation measure. Workstation-wide peak memory and behavior under sustained load remain unmeasured.

The baseline made three retrieval calls, including one that reached the three-second evidence deadline. On the two evidence-probe turns, the baseline supplied two qualified explanations and the final candidate abstained both times, with no proposals to verify. Warm latency includes differences in generation and retrieval workload. An intermediate candidate attempt had a 23.34-second warm median. The final run used fewer prompt tokens, and generation consumed the most warm-stage time. Broader measurement is needed to assess throughput and clinical reasoning. P3 uses targeted fictional scenarios alongside the preserved historical clinical replay.

| Area | Verification boundary |
| --- | --- |
| Four roles | Microsoft Edge with the production client and isolated fictional workspace. |
| Intake and authorized memory | Chat-based symptom and follow-up journeys, patient chart request and model-free emergency handling. |
| Documents | Mixed 50-page browser upload and review. Application API checks literal corrections, original file preservation and a source-bound urgent lab result. |
| Discovery and appointments | Cached hospital coverage and locally approved fictional doctor discovery. The application API checks internal booking, moving, conflicts and cancellation. No external appointments or messages. |
| Clinical workflow | Doctor chart access after association, patients barred from unapproved drafts, exact-revision review, patient acknowledgement, scoped withdrawal and revocation. |
| Recovery | A fresh application process reads the conversation after a new login. SQLite restore recovers original report bytes and rejects pre-restore sessions. |
| Provider behavior | Live Ollama, deliberate loopback outage and intercepted public-adapter payloads. The Gateway suite covers provider error contracts, including bounded retry and timeout behavior. Live Groq access was outside this run. |

In the live overlap check, the second clinical request received a busy reply in 52.02 ms and an independent emergency received guidance in 20.55 ms. Edge reset the composer 38.45 ms after Stop generation. The cancelled turn was absent from stored history and the following local request completed in 20.96 s. These measurements verify admission and recovery for a single overlap. The timed abort measures the client reset, while the lack of persistence and successful next turn verify the application behavior after disconnect.

The public packet contains fictional inputs and replies. Browser screenshots, SQLite files, temporary credentials, operating-system identifiers and unsanitized captures stay in ignored `data/` directories. The package verifies its artifact checksums and independently verifies the published case bank and Gateway wheel hashes.

## Security and privacy review

- The application exercised separate owner and caregiver accounts, chart authorization, revoked sharing, guest document isolation, deletion of stale attachment context and cross-origin write denial. The thirteenth chat request from one actor within a minute was rejected. Synthetic adapter payload inspection verified that a healthcare greeting can use the public route and private history redirects to Ollama. The local adapter received masked fictional identifiers and the literal clinical value. The remote adapter used intercepted transport and received no private message.
- This was a defensive inspection and regression check. The controlled injection prompt was handled without invoking a provider. The results do not establish resilience to arbitrary document or conversational injection. Data remains local but stored records and backups still rely on OS access and disk protections. No production MFA, independent privacy review or general workstation isolation is established by this phase.
- The OSV query sent only public package names and versions. It checked 128 Python and npm lockfile versions and returned matches for Pillow `13.0.0`, the base PyTorch version `2.10.0`, and Transformers `4.57.6`. The inspected document path uses Pillow decoding and transformation without `ImageMath`. The app uses no TorchScript compilation of submitted text or code. The optional embedding loader uses pinned local artifacts, safetensors, `local_files_only=True` and `trust_remote_code=False`. The inspected app does not expose a Transformers serving endpoint, trainer, checkpoint upload, or model export. These constraints reduce the relevant exposure. The pins still carry the advisory matches and require compatible remediation and revalidation before wider use. [Pillow advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) · [PyTorch advisory](https://github.com/advisories/GHSA-rrmf-rvhw-rf47) · [Transformers advisory records](../../evaluations/v0.6/p3-integration/P3_RESULTS.json)

## Freeze decision

Present V0.6.4 for owner review as a local research freeze candidate. Review unresolved medication and follow-up paraphrases, model reasoning and evidence utility, dependency remediation and clinical safeguards before proceeding to P4. CPU inference continues to dominate response time, and one local inference slot limits throughput. Representative handwriting, OCR, speech, translations, accessibility, independent clinical review and clinical accuracy remain outside the P3 verification scope. Track A stays paused after A1. [Track A resumption point](../TRACK_A_A1_FEASIBILITY.md#4-proposed-qlora-mechanics-experiment)
