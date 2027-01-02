# EzCare V0.6.2 P2 clinical reasoning and evidence

P2 refines the P0 and P1 chat path in FastAPI, LangGraph, SQLite and the pinned EzCare Gateway. It uses the installed MedGemma locally for private semantic interpretation. Groq remains available for eligible general tasks. The research PoC requires independent clinical validation. [P0 safeguards](P0_SAFETY_AND_PRIVACY.md) · [P1 implementation](P1_CONVERSATIONAL_INTELLIGENCE.md) · [P2 evaluation](../../evaluations/v0.6/p2-reasoning/README.md)

```mermaid
flowchart TD
    A[Current message and authorized episode] --> B{Independent P0 check}
    B -->|Urgent| C[Immediate deterministic guidance]
    B -->|Continue| D{Report or chart follow-up}
    D -->|Applicable| E[Authorize and retrieve original local records]
    D -->|Clinical conversation| F[Bounded MedGemma proposal through Gateway]
    F --> G[Validate literal spans and resolve previous question]
    G --> H{Qualified possibility needs evidence}
    H -->|Yes| I[Check applicable local excerpts and conflicting signals]
    H -->|Remaining scope| J[Question or conservative uncertainty]
    I --> J
    E --> K[Literal fields, review status and context]
    J --> L[Recheck release authority and display]
    K --> L
```

## Conversation

P1 could lose the topic after displaying chart entries. P2 recognizes a generic immediate next-step request from a chart response, reauthorizes the same selected profile and starts an episode with one question about the patient's current concern. That path uses no model call and sends no chart details to a provider. A future response continues through the privacy-aware clinical path. Record consent and backend authorization still control access, dispatch and release. [Chart follow-up](../../backend/agents/patient_memory.py) · [Chat routing](../../backend/api/chat.py)

The immediate pending question can bind a compatible temporal, severity, binary or unknown answer. A duration supplied in response to a severity question is recorded as duration. A binary answer leaves open and alternative questions unresolved. Short answers retain question and patient-turn provenance when they answer the indicated dimension. Corrections retain the previous observation as contradicted. Conservative concept overlap detects repeated questions even when MedGemma changes their reported dimension. A semantic topic reset requires evidence present in the current message. A recognized medical alias can resolve back to a unique literal span in that message. Generated questions remain bounded to one focused request per displayed reply. [Episode reconciliation](../../backend/agents/clinical_state.py)

The updated proposal asks for discriminating facts and at most two possible conditions that merit checking. Model-reported symptoms must match the current patient text. An English clinical possibility appears only after its condition and two distinct observed features align with an applicable source and the available evidence checks find no conflict. Terms without enough support remain internal. The app gives qualified wording and a clinician-assessment option. P0 owns emergency classification and lead guidance. The output findings are semantic and lexical checks on fictional evidence, with no diagnosis or new urgency thresholds. [Reasoning and release logic](../../backend/agents/clinical_conversation.py)

## Local evidence

The runtime uses the active archived clinical collection, its passage proofs and the existing approved textbook collection. The candidate adds four short original education summaries backed by attributable government health information. These summaries are application references, with no new dataset acquisition or training. The evaluation configuration records the exact index and proof digests, source kinds and license counts. [NIDDK on bladder infection](https://www.niddk.nih.gov/health-information/urologic-diseases/bladder-infection-uti-in-adults/symptoms-causes) · [NIDDK on reflux](https://www.niddk.nih.gov/health-information/digestive-diseases/acid-reflux-ger-gerd-adults/symptoms-causes) · [NHLBI on anemia](https://www.nhlbi.nih.gov/health/anemia/symptoms) · [MedlinePlus on sinusitis](https://medlineplus.gov/ency/article/000647.htm)

Clinical claim queries use normalized terms from accepted conversation observations and the candidate condition. Existing SQLite FTS search, dense retrieval, rank fusion and local reranking remain available on the same runtime. A matching curated card can take the lexical path, which also checks for conflicting excerpts. Clinical ranking favors guidelines and government education ahead of systematic reviews. It excludes weaker evidence classes and checks known age, pregnancy and animal-study markers. Existing publication and export constraints continue to govern excerpts. The rule cannot infer an unstated age or guideline context, or detect every contradiction. Local clinical review still needs to assess applicability and confirm that the source supports each patient-facing claim. [Retrieval](../../backend/rag/retrieval.py) · [WHO guideline contextualization](https://www.who.int/publications/i/item/9789289060028)

## Reports and performance

The report path displays literal labels, results, units, ranges, flags, methods, page and transcription review state where available. A historical comparison names the upload order and shows both ranges, pages and source states. Upload order may differ from specimen order. Comparability depends on the source reports and their methods. Existing P0 handling of a critical result takes precedence over interpretation. When the owner explicitly asks to relate a report to their history, the application checks that the report belongs to the same authorized profile and displays only related records with provenance. The history selection stays outside the model prompt. [Report handling](../../backend/agents/care_chat.py) · [MedlinePlus laboratory result guide](https://www.medlineplus.gov/lab-tests/how-to-understand-your-lab-results/)

The private structured proposal keeps the main symptom and recent facts, sends fewer previous questions and uses a 185-token generation cap. The existing local encoders use two PyTorch threads and the case-dependent claim retrieval path has a bounded three-second wait. CPU inference defaults to one private app request at a time per process. A competing clinical request can receive a retry message immediately, while P0 emergency handling continues independently. The admission check runs before Gateway inference and preserves Gateway's own rate limits, cancellation and circuit accounting. `OLLAMA_PRIVATE_CONCURRENCY` accepts values from 1 to 4 for operators with different hardware. [Gateway binding](../../backend/providers/chat.py) · [Environment options](../../.env.example)

The frozen replay, adaptive set, evidence queries and browser probes describe the observed benefits and failures on this workstation. Judge changes in question quality, clinically appropriate differentials, multilingual behavior and safe disposition against adjudicated fixtures before considering a release. Track A and the reserved held-out evaluation remain paused for owner review.
