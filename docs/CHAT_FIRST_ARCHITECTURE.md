# Chat-first architecture

The guest entry point and patient sign-in open the health assistant. Doctor and operator workspaces expose dedicated views of the same assistant. Dashboard pages stay available for detailed review, record management and operational oversight.

## Request flow

1. A deterministic emergency and scope check runs before inference. The care graph handles explicit actions and can ask MedGemma for a plan when a workspace request is ambiguous. The validated plan holds up to three workflow steps. It exposes role-filtered tools and required context, and leaves profile selection and consequential confirmations with the server.
2. The typed registry invokes the same signed-in FastAPI handlers used by the dashboard. Each handler rechecks the account, role, current profile or case and consent at execution. Only explicit registry handlers are callable. Models cannot execute registry writes or supply arbitrary routes or SQL.
3. The assistant emits version 1 cards containing bounded text, table rows, structured form fields and opaque action IDs. React renders fixed components and validates links. The model does not supply markup or action definitions.
4. Selecting a write prepares the typed values and issues a separate confirmation bound to session, conversation, revision and expiry. The final request claims it atomically in SQLite and then calls the normal write handler. Duplicate confirms receive the prior result or a conflict. A running or uncertain action is never automatically retried. The dashboard reads the same record on navigation.
5. Private record cards and form results are transient. The transcript stores a neutral workspace message and the minimum context needed to resolve the next step. Private record values stay out of provider history. Read tools reload data on request and recheck access. Patients can ask to switch profiles and confirm the selection in chat.

6. Authorized report explanations and clinician chart draft summaries use bounded source rows. The server rechecks current access and the source snapshot after local generation. Public discovery keeps fresh, recent and snapshot results labelled separately.

7. V0.5.1 selects relevant profile records locally for specific questions. Symptom follow-ups carry a small structured patient-reported snapshot. The assistant asks for missing details and uses emergency rules independently of inference. Public patient education applies title and excerpt relevance, source type and population checks before choosing citation-linked claims. See [memory and proactive assistance](MEMORY_AND_PROACTIVE_ASSISTANCE.md) and [V0.5.1 verification](V051_REFINEMENT_REPORT.md).

Cards expire after 15 minutes. Cancelling an action before confirmation prevents it from running. A confirmed action has the normal authorization and conflict checks. An unexpected process exit between the database mutation and receipt finalization leaves the action in an uncertain state. Users can check the dashboard before submitting a new transaction.

## Connected care and alerts

Appointment confirmation uses live in-app slots. A public directory listing routes to its sourced contact details. A patient shares categories on an accepted consultation. The report-sharing card states that granting the reports category shares all reviewed reports in that case. The application does not offer a single-report grant.

Approved follow-ups and care tasks are persisted and read by both views. Daily and weekly schedules use fixed time intervals. Restart catches up the latest overdue occurrence and continues the cadence. Quiet hours use the workstation clock. Scheduled appointment alerts are bound to booking and slot time. An in-app alert is a reminder, with no external delivery or continuous clinical monitoring.

Adaptive intake asks about reported symptoms, duration, severity, existing medicine/allergy context, contradictory changes and whether an already reviewed report is relevant. A clinician confirms any downstream interpretation. The exact current clinical draft revision is approved or rejected through the existing care service.

[Tool registry](TOOL_REGISTRY.md) · [Model routing](MODEL_ROUTING.md) · [Verification](CONVERSATIONAL_E2E_TEST_REPORT.md)
