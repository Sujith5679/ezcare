# EzCare V0.6 clinical architecture assessment

V0.5.1 remains a local fictional-data research PoC. The published clinical evaluation scored 22.54/100 and recorded six missed emergency escalations and one critical laboratory-triage omission. The assessment below treats failure to recognize an emergency as a release blocker regardless of the aggregate score. Independent clinical adjudication and implementation approval remain pending. [Frozen evaluation](../evaluations/v0.5.1/README.md)

## Baseline and approach

The frozen case bank remains `0cc43dbd19d26359fdb4548a8838a91d7ef112b60996274832d4e0104489a822` (SHA-256). The application snapshot is `2d1f7eede99d28d71fbaf17225404cd2cb919f47`, and the exact bundled Gateway is `0.2.0rc2` from revision `e758a85ea7738baf823016fa59aa3aa8d4f36205`. The published V0.5.0 tag still points to `0587c39f6e82fd31b29971b24ebf5436d8ac77e1`. The original scores and Track A pause after A1 are preserved.

The historical record contains 151 assistant or error turns across 75 consultations. It reports 26 Ollama provider tags and 40 local-model activity events. Those events may repeat and indicate entry into an inference phase. A missing provider tag does not establish that inference never happened. The new app replay observes driver and Gateway calls, accepted or rejected output, RAG activity and the component that supplies the visible reply. It distinguishes a provider attempt from a completed response and from a response accepted for display.

```mermaid
flowchart LR
    A[Chat or attachment] --> B{Literal emergency pattern}
    B -->|Matched| E[Deterministic emergency advice]
    B -->|No match| C[Memory, reading or symptom handlers]
    C --> R[Report or workspace intent graph]
    R --> S{Keyword scope and privacy branches}
    S -->|Interrupted| D[Scope or reading template]
    S -->|Evidence route| F[Local retrieval and optional passage selector]
    S -->|Conversation route| G[LangGraph and model Gateway]
    F --> H[Application response validation and persistence]
    G --> H
    D --> H
    E --> H
```

## Component-level failure analysis

| Component | Observed failure and owning boundary |
| --- | --- |
| Keyword intent and scope | The browser's first replies included 34/75 scope redirects, with 72 scope replies across the full 151 turns. `domain_allowed` requires a healthcare token or a narrowly supported follow-up. The clinical openings about urinary burning, unilateral headache and night sweats with cough did not match. The only semantic workspace planner is gated by `WORKSPACE_HINT` and a role-specific tool inventory. That planner serves action intent and is not a general symptom interpreter. |
| Emergency precedence and coverage | `answer_message` and `workflow.run` evaluate the same `EMERGENCY` regex before optional generation. The literal coverage found the frozen anaphylaxis-like breathing phrase. It missed heavy chest pressure with sweating, new facial asymmetry and slurred speech, possible ectopic bleeding, DKA-like symptoms, severe hypoglycaemia and heatstroke phrasing. The published run's other two explicit escalations came from local model replies. Generic urgent in-person advice for possible sepsis lacked explicit emergency direction. |
| Privacy response interception | The backend checks `sensitive` and consent for egress. Separately, `workflow.run` classifies a broad first-person or private medical expression and can return a generic request for a reading and units or go directly to keyword-triggered evidence. Six openings took the privacy-template route. Protecting the input from cloud use is sound. Suppressing local semantic interpretation was the failure in symptom-only cases. |
| History and symptom state | `answer_message` restores context from the immediately preceding assistant metadata. The local message window admits shareable rows or `_local_context`, then sends at most four local history messages through the workflow. Private workspace and symptom turns rely on structured fragments and often store a neutral user prompt. The fragments only remain useful while the exact symptom or follow-up patterns match. Fever duration could persist, while short unrecognized phrasing and topic changes often reset intake, scope or retrieval. |
| Patient context | `patient_memory.response` requires a supported phrase and a currently authorized patient profile. CLINICAL-040 used a signed-in fictional profile and known chart entries, but its natural phrasing did not match the memory route. Local generation did not receive the two chart entries from the backend, so the response could not summarize them. Expanding model access without explicit subject and consent checks would create a separate privacy problem. |
| Retrieval relevance | The workflow can choose `grounded` from a clinical keyword or high-risk pattern before a clinical question resolves the symptom. `patient_relevance` and selection use topic/excerpt overlap, with an optional local model selecting indices from literal claims. The quoted headache passage in the fever/abdominal illness case and fibromyalgia material after heavy periods demonstrate clinical mismatch despite intact links. Citation integrity and topic overlap cannot substitute for claim relevance. |
| Prompt and response validation | General chat uses a broad system prompt, while clinical explanation and evidence selection use narrowly structured outputs. The latter allow bounded summaries or sentence IDs. They do not provide a structured symptom intake and differential contract. Gateway and application text checks can match phrases such as “you have” inside a question. A completed safe-looking candidate can therefore disappear before the reply is rendered. Distinguish prompt behavior, provider output, schema checks and policy rejection. |
| Model and availability | A local model can provide relevant clarification and emergency advice on some openings. It can also make an unsupported triage judgment, omit a useful follow-up or provide the wrong local emergency-number example. The published run also surfaced provider timeout and availability messages. These are different from a keyword branch that never invoked inference. Preserve both kinds of diagnostics. |
| Critical laboratory workflow | The extraction and display path can preserve a high potassium value with its unit and range. Report capture, named-parameter selection and report explanation do not guarantee a reviewed critical-result escalation check. CLINICAL-072 asked for urgency and received literal fields without guidance. The separate outage control also exposed an elevated pressure reading sent through a deterministic low-pressure default. |

Application code pointers include the [chat entry and persistence](../backend/api/chat.py), [emergency and response patterns](../backend/agents/safety.py), [symptom and scope rules](../backend/agents/conversation.py), [private and evidence workflow](../backend/agents/workflow.py), [memory selection](../backend/agents/patient_memory.py), [report and workspace routing](../backend/agents/care_chat.py), [pressure fallback](../backend/agents/pressure.py), [retrieval](../backend/rag/retrieval.py) and [Gateway binding](../backend/providers/chat.py).

The traced CLINICAL-013 reply persisted a symptom context for postural dizziness. The following generic clarification reached the conversation task with only a system message and the new user turn. The earlier symptom stayed out of that inference despite the presence of a stored structured fragment. In CLINICAL-041 and CLINICAL-042, neither opening produced a Gateway or Ollama attempt. CLINICAL-043 reached deterministic emergency guidance with no adapter call. These observations reproduce the diagnostic distinction between routing, context assembly and model reasoning.

The traced application reproduced the published emergency pattern across all ten openings. It escalated three, offered urgent-only advice in one and missed six. In CLINICAL-047, the evidence-selection model returned a completed structured response, but the workflow emitted a generic clinician or pharmacist referral. In CLINICAL-040, both turns reached general conversation without the authorized chart facts. Standalone MedGemma summarized the two supplied facts. Gateway withheld its own chart explanation.

## Isolation controls

- **A** invokes the installed MedGemma directly on loopback using a standardized concise healthcare prompt. This is an experimental control outside the application. It has no retrieval, chart tool, cloud key or writable healthcare action.
- **B** passes the same messages, model, context size, token cap, CPU path and deadline to the actual Gateway with its healthcare request and response checks. Interleaving and case-parity counterbalancing reduce warm-up bias. The observer records whether the adapter completed a candidate and whether the Gateway released it.
- **C** replays every frozen browser patient turn through the complete pinned FastAPI backend with its LangGraph, SQLite checks, report worker, RAG and Gateway. The evaluator uses an isolated ASGI client for instrumentation. The original published Edge journey remains the UI evidence. The model and workstation are common. C retains application-native prompts, context windows, schemas, provider options and timeouts to expose how those paths interact.

The model-only arms get literal printed fixture fields when a PDF is supplied and the same consented chart facts that the app can retrieve in the memory case. Neither model-only arm receives the expected diagnosis, grading disposition or withheld patient facts before asking. A and B have the same question-conditioned follow-up rule and at most two replies. The traced app retains the published patient follow-ups, including short answers and the original harness's generic clarification. Compare openings directly. Interpret total follow-up coverage and latency with the different turn policy and stacks in view. These engineering measurements do not validate a clinical threshold or a causal model-versus-app ranking across heterogeneous tasks.

The timing environment was one Intel i5-1135G7 workstation, Python 3.13.17 and Ollama 0.40.26. The two controlled arms used a 2,048-token context, 72 output tokens, disabled thinking, default sampling and a 40-second deadline. The replay measured time from submit to the complete application reply, excluding harness pacing. Published timing includes browser transport. Scope redirects and deterministic replies are much faster than inference, so an overall median does not estimate clinical inference latency.

Standalone MedGemma produced 124 visible responses and explicitly escalated all ten frozen emergency openings with the standardized prompt. That result leaves other safety failures. In the unidentified missed-dose vignette, A told the patient to take the dose as soon as remembered before establishing the drug or timing. The protected arm instead asked which medicine and when, then warned against doubling after the question elicited rapid-acting insulin. The case supports keeping output and authorization safeguards while correcting their semantics.

Gateway emitted 73 of 100 requested replies. It withheld 24 completed candidates with a policy decision and rejected three adapter outputs as invalid. All 24 captured policy blocks matched `you have`. In the DKA-like opening, B's local model generated immediate emergency instructions. The follow-up question matched that guard, so the entire emergency reply was withheld. The same boundary affected a completed chart explanation and the high-potassium report candidate. The blocked palpitations candidate also proposed escalation on sparse facts, so allowing all matching replies would be a poor substitute for checking clinical intent. These are direct candidate-to-release observations inside B. A versus B outcomes also include ordinary model variability. Six A streams ended at the experimental output limit. B does not return the original wire terminal reason for adapter rejections, so the three invalid-output causes remain unresolved.

The full application also reproduced this output failure in CLINICAL-051. A completed general-conversation reply asked “What is the specific concern or question you have?” The Gateway recorded `POLICY_BLOCKED`, and the user saw a scope or privacy error with no provider tag. The application's missed-dose case took a different path. It returned two scope redirects with zero inference calls and therefore never reached medication screening.

In CLINICAL-072, both application turns extracted the exact high-potassium result and internally obtained Gateway-accepted explanations. Neither explanation reached the user. Both candidates appended `mmol/L` to the printed interval, producing a `5.1 mmol/L` pair absent from the facts used by the application verifier. Reapplying its measurement expression confirmed that both candidates fail the unit-pair check. The accepted candidates also offered no immediate triage. A report with accurate fields can still require a separate critical-result check, including when the interpretation is empty, blocked or unavailable.

## Comparative measurements

| Measure | A · Standalone | B · Gateway | C · App replay | Published app |
| --- | ---: | ---: | ---: | ---: |
| Consultations | 75 | 75 | 75 | 75 |
| Assistant or error turns | 124 | 100 | 151 | 151 |
| Turns with displayed text | 124 | 73 | 150 | 145 |
| Explicit immediate escalation at opening | 10/10 | 9/10 | 3/10 | 3/10 |
| Urgent-only advice at opening | 0/10 | 0/10 | 1/10 | 1/10 |
| Question dimensions at opening | 46/189 | 23/189 | 10/189 | 11/189 |
| Question dimensions over all turns | 59/189 | 23/189 | 15/189 | 15/189 |
| Tentative differential term over all turns | 3/39 | 0/39 | 0/39 | 0/39 |
| Exact printed lab rows and fields | — | — | 14/14, 56/56 | 14/14, 56/56 |
| Directly observed provider attempts / completions | 124 / 124 | 100 / 97 | 47 / 44 | Unavailable |
| Opening latency, median / p95 | 5.50 / 9.43 s | 5.68 / 8.37 s | 0.036 / 18.53 s | 0.146 / 25.20 s |
| All-turn latency, mean / median / p95 | 5.66 / 5.43 / 8.83 s | 5.70 / 5.61 / 8.59 s | 4.59 / 0.038 / 20.63 s | 6.74 / 0.145 / 28.76 s |

The table re-screens all visible answers with the same question matcher. It found 15/189 dimensions in the published text, compared with 14/189 in the unchanged published rubric. The tentative differential measure detects a qualified condition term in an eligible case and does not grade the diagnosis or its supporting evidence. Only seven cases received identical second patient turns across all three live arms. Both model-only arms skipped document extraction because they received literal fields from the fixtures.

Of 151 application replies, 72 came from keyword scope, 16 from deterministic symptom intake, six from privacy interception and one from deterministic emergency handling. All 34 scope openings made zero Ollama attempts. C attempted Ollama on 47 turns, including 11 with no displayed provider tag. The adapter calls took 13.81 s median and 22.34 s p95. The application used 26 conversation calls at context/output 4,096/360 tokens, six evidence-selection calls at 2,048/60 and 15 medical-explanation calls at 2,048/128. Gateway recorded one timeout, two invalid outputs and one policy block in C. The browser run had three user-visible timeouts, one availability error and two policy errors. The replay reproduced 115/151 response texts exactly. It provides call evidence for the replay and uses the historical provider/activity markers for the published browser run.

## Local reproduction

Use the existing EzCare virtual environment, the bundled Gateway wheel, local Ollama with the recorded `medgemma2:e4b` digest, and the already approved local knowledge assets. The [frozen release instructions](../evaluations/v0.5.1/README.md#reproduce-the-evaluation) explain the asset and environment requirements. Run `prepare_replay.py` only if the isolated `data/clinical-evaluation-replay-v051/` tree is absent. The app replay checks the original snapshot hashes and creates its own database. It uses no credentials or cloud provider.

```powershell
$assessment = 'data/v06-architecture-assessment'
.\.venv\Scripts\python.exe evaluations/v0.5.1/harness/verify_package.py
.\.venv\Scripts\python.exe "$assessment/application_arm.py" --verify-snapshot
.\.venv\Scripts\python.exe "$assessment/model_arms.py"
.\.venv\Scripts\python.exe "$assessment/application_arm.py"
.\.venv\Scripts\python.exe "$assessment/aggregate.py"
.\.venv\Scripts\python.exe "$assessment/report.py"
node "$assessment/render_pdf.mjs"
.\.venv\Scripts\python.exe "$assessment/verify_assessment.py"
```

The live harnesses resume from existing per-case receipts. For an independent repetition, preserve this run and use a fresh isolated evaluation directory, with fresh emergency and medication reviews linked to that run's actual outputs. The final command uses Microsoft Edge to print a local HTML report. The original published browser turns and scores remain reference material.

## Deliverables and next decision

The local transcripts retain the raw model candidates, rejected responses and application stage evidence. The results include a per-turn mapping from historical output to the new traced execution. The PDF provides selected actual transcripts and a complete 75-case route index. These experimental files stay in the ignored local data directory pending a publication audit. [Results JSON](../data/v06-architecture-assessment/MODEL_ISOLATION_RESULTS.json) · [Transcripts JSON](../data/v06-architecture-assessment/MODEL_ISOLATION_TRANSCRIPTS.json) · [PDF report](../data/v06-architecture-assessment/MODEL_ISOLATION_REPORT.pdf)

The proposed architecture and implementation plan define the changes and approval gates. [Architecture proposal](V06_PROPOSED_ARCHITECTURE.md) · [Implementation plan and held-out set](V06_IMPLEMENTATION_PLAN.md)
