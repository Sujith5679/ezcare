# Memory and proactive assistance

## V0.5.1

For a question about the selected profile, the server checks local record consent and caregiver permissions before selecting the relevant normalized records. Profile, report, timeline, task and internal appointment results are read from their local source tables. History cards show provenance, state and date. Timeline notes can be marked current, historical, resolved or unconfirmed, then corrected or deleted. Report values retain their manual corrections, units and printed ranges. Signed clinician findings are read only from approved drafts.

Symptom continuity stores fields explicitly supplied by the user, such as onset, measured temperature and symptom type, in local conversation metadata. A new topic or profile selection changes the context. Revoking profile or caregiver access clears the affected selection and symptom context. Users can delete the conversation or remove a manually saved note in the timeline. Guest continuity is session-bound. Explicit registration consent transfers the latest symptom summary as a user-reported unconfirmed note together with the previously supported temporary records.

## V0.4.2 baseline

SQLite holds the transcript and structured workflow context. The assistant assembles at most eight eligible history messages for online dialogue and up to four local dialogue messages for on-device generation. The server keeps online-shareable turns distinct from local context. A conversation that has held private records or readings stays local. A new conversation can use the account's online preference when its current request is eligible.

A report, consultation or family profile reference comes from a prior authorized selection. Current profile ownership, chart scope, report state and consent are checked when the reference is used again. The backend persists the contextual reference and a minimal acknowledgement for private turns. Model output never becomes a patient measurement or a signed chart entry. Review, correction, deletion and export remain in the existing record APIs and portals.

Changing a profile invalidates previous interaction grants. Action grants are revision-bound, session-bound and expiring. A repeat confirmation uses an existing receipt where applicable. Regenerating an ordinary response is a fresh inference call ending in a new transcript turn. It does not replay an old write. Users can ask for the workflow again after a grant expires.

The local scheduler checks persisted tasks, scheduled appointments, recurrence and reminder state. It recovers the latest due recurrence after a restart and keeps the original cadence. Quiet hours and notification preferences apply to the scheduler. Approved care tasks, due notices and consented patient-reported worsening use the existing notification records. The visible chat window refreshes unread notices every 25 seconds and on return to the tab. The patient and clinician dashboards use the same queue.

The scheduler operates while EzCare is running and catches up on restart. The app does not promise clinical monitoring, medical escalation coverage or delivery outside EzCare.
