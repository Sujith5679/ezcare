# EzCare V0.6.3 P2.1 reasoning diagnostics

P2.1 investigates why the local assistant omitted useful questions and qualified explanations. The changes are confined to the existing episode reconciliation, private MedGemma prompt, question checks and local evidence verification. FastAPI, LangGraph, the pinned Gateway, SQLite and P0's independent emergency and laboratory routes retain their existing roles. [P0 policy](P0_SAFETY_AND_PRIVACY.md) · [P1 conversation](P1_CONVERSATIONAL_INTELLIGENCE.md) · [P2 evidence](P2_CLINICAL_REASONING_AND_EVIDENCE.md) · [P2.1 evaluation](../../evaluations/v0.6/p2.1-diagnostics/README.md)

## Root causes

| Failure | Diagnostic evidence | Targeted response |
| --- | --- | --- |
| The P1 to P2 follow-up score fell from 64 to 56 of 189 | The shared screen found 52 expected dimensions in raw P1 questions and 56 in raw P2 questions. P2 omitted eight proposed dimensions from displayed replies compared with five in P1. Other displayed text contributed eight dimensions in P2 and 17 in P1. The loss was concentrated after proposal generation. The texts alone do not identify every rejection reason. | Keep semantic question checks, permit distinct non-equivalent questions within broad categories, preserve answers already supplied and choose one useful timing or course fallback when available. |
| The frozen differential score fell from 1 to 0 of 39 | P2 reached the evidence check on ten turns. Six ended with insufficient claim support, three found no evidence and one timed out. Eighty other traces recorded too few usable observations. | Preserve complete literal symptom phrases, improve equivalence between patient wording and the source, and retain abstention when the full claim cannot be supported. |
| Retrieval surfaced an appropriate reference but verification failed | In the paired P2 reflux probe, the Gateway accepted the condition proposal and the app retrieved the NIDDK reference. Reconciliation retained “sour liquid” and discarded the part describing its return to the mouth. The verifier could account for only one supported symptom. | Expand an explicitly selected span to a unique, recognized clinical phrase that is actually present. Normalize the same concept in the approved excerpt. Require two distinct observed features and the full condition anchor. [NIDDK symptom reference](https://www.niddk.nih.gov/health-information/digestive-diseases/acid-reflux-ger-gerd-adults/symptoms-causes) |
| Additional findings could split an episode | The P2 replay of CLINICAL-034 lost prior fatigue after a model-assigned topic switch on a turn with newly reported symptoms. A valid current span established that the symptom was real and did not establish a topic change. | Advance the same subject's episode unless the user explicitly changes topic or the existing subject, profile or expiry rules indicate a boundary. |
| Medication identity, timing and negatives could disappear from prompt context | P2 kept a maximum of four recent observations plus the first symptom. It stored broad question categories without a specific last-dose timing dimension. The medication probe kept a drug name but failed to bind the later timing answer. | Reserve prompt space for relevant medication and history facts. Distinguish a reported name from a medicine the person asks about. Bind a literal timing reply only to a compatible pending question. Questions about changing treatment still carry no authority. [MedlinePlus medicine safety](https://medlineplus.gov/ency/patientinstructions/000766.htm) |
| A usable clinical proposal could fall through to general clarification | An early P2.1 probe proposed two verified symptoms and a focused duration question but also labeled the same message unclear. The Gateway accepted it. The app displayed no question about the reported symptoms. | Reconcile an unclear intent against independently verified observations before dispatch. A label of unclear alone can no longer discard two distinct validated clinical observations. |

## Release and verification boundaries

```mermaid
flowchart LR
    A[Authorize subject and check P0] --> B[Preview compatible short answer in bounded state]
    B --> C[Ask local Gateway for one structured proposal]
    C --> D[Reconcile verified literal spans]
    D --> E[Check question relevance and repetitions]
    D --> F[Retrieve evidence only for a supported candidate]
    F --> G[Verify condition, population, two features and conflicting evidence]
    E --> H[Release after authorization recheck]
    G --> H
```

Explicit warnings can still short-circuit the entire clinical model path. P0's independent report rules retain original values, ranges and source review. The Gateway sees only the authorized, minimized local context from the existing private task. The application's release layer still owns citations and abstention. Model examples, treatment questions and hypothetical medication names carry no record-writing or clinical approval authority. [Episode and answer binding](../../backend/agents/clinical_state.py) · [Prompt and release logic](../../backend/agents/clinical_conversation.py) · [Evidence retrieval](../../backend/rag/retrieval.py) · [Gateway policy](../../backend/agents/clinical_output.py)

The case comparison uses the unchanged frozen consultations and a separate adaptive cohort. The isolation protocol also traces equivalent fictional patient turns through native MedGemma, identical structured Gateway requests and the complete application. Proposal-stage question overlap, source term overlap, state retention and language guard flags measure engineering behavior. They require independent clinical adjudication before anyone uses them to infer clinical accuracy. Read the observed regressions and decision gate in the [evaluation](../../evaluations/v0.6/p2.1-diagnostics/README.md).
