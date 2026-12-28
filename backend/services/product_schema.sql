CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY, actor TEXT REFERENCES users(id) ON DELETE SET NULL,
    event TEXT NOT NULL, target TEXT, created INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS audit_by_created ON audit_events(created DESC);
CREATE TABLE IF NOT EXISTS recovery_codes (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS credential_documents (
    id TEXT PRIMARY KEY, doctor TEXT NOT NULL REFERENCES users(id),
    revision INTEGER NOT NULL, label TEXT NOT NULL, mime TEXT NOT NULL, body BLOB NOT NULL,
    created INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS credential_files_by_revision ON credential_documents(doctor,revision);
CREATE TABLE IF NOT EXISTS credential_submissions (
    doctor TEXT NOT NULL REFERENCES users(id), revision INTEGER NOT NULL,
    snapshot TEXT NOT NULL, created INTEGER NOT NULL DEFAULT (unixepoch()),
    PRIMARY KEY(doctor,revision)
);
CREATE TABLE IF NOT EXISTS case_events (
    id INTEGER PRIMARY KEY, care TEXT NOT NULL REFERENCES care_requests(id) ON DELETE CASCADE,
    event TEXT NOT NULL, actor TEXT REFERENCES users(id) ON DELETE SET NULL, note TEXT NOT NULL DEFAULT '',
    created INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS case_events_by_case ON case_events(care,id);
CREATE TABLE IF NOT EXISTS intake_answers (
    entry TEXT NOT NULL REFERENCES symptom_intakes(id) ON DELETE CASCADE,
    question TEXT NOT NULL, answer TEXT NOT NULL, updated INTEGER NOT NULL DEFAULT (unixepoch()),
    PRIMARY KEY(entry,question)
);
CREATE TABLE IF NOT EXISTS memory_notes (
    id TEXT PRIMARY KEY, profile TEXT NOT NULL REFERENCES health_profiles(id),
    actor TEXT NOT NULL REFERENCES users(id), body TEXT NOT NULL,
    created INTEGER NOT NULL DEFAULT (unixepoch()), updated INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS memory_notes_by_profile ON memory_notes(profile,updated);
CREATE TABLE IF NOT EXISTS draft_history (
    id INTEGER PRIMARY KEY, draft TEXT NOT NULL REFERENCES clinical_drafts(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL, kind TEXT NOT NULL, origin TEXT NOT NULL, body TEXT NOT NULL,
    state TEXT NOT NULL, due INTEGER, note TEXT NOT NULL,
    created INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS draft_history_by_draft ON draft_history(draft,id);
CREATE TABLE IF NOT EXISTS draft_evidence (
    draft TEXT NOT NULL REFERENCES clinical_drafts(id) ON DELETE CASCADE,
    sha256 TEXT NOT NULL, citation TEXT NOT NULL,
    PRIMARY KEY(draft,sha256)
);
CREATE TRIGGER IF NOT EXISTS draft_history_created AFTER INSERT ON clinical_drafts
BEGIN
    INSERT INTO draft_history(draft,revision,kind,origin,body,state,due,note)
    VALUES(NEW.id,NEW.revision,NEW.kind,NEW.origin,NEW.body,NEW.state,NEW.due,NEW.review_note);
END;
CREATE TRIGGER IF NOT EXISTS draft_history_changed AFTER UPDATE OF revision,state ON clinical_drafts
WHEN NEW.revision <> OLD.revision OR NEW.state <> OLD.state
BEGIN
    INSERT INTO draft_history(draft,revision,kind,origin,body,state,due,note)
    VALUES(NEW.id,NEW.revision,NEW.kind,NEW.origin,NEW.body,NEW.state,NEW.due,NEW.review_note);
END;
CREATE TABLE IF NOT EXISTS care_tasks (
    id TEXT PRIMARY KEY, profile TEXT NOT NULL REFERENCES health_profiles(id),
    care TEXT REFERENCES care_requests(id), draft TEXT REFERENCES clinical_drafts(id),
    kind TEXT NOT NULL CHECK(kind IN ('goal','check_in','medication','follow_up')),
    title TEXT NOT NULL, due INTEGER NOT NULL, notified INTEGER NOT NULL DEFAULT 0,
    outcome TEXT CHECK(outcome IN ('done','missed','worse')), reported INTEGER,
    created INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE UNIQUE INDEX IF NOT EXISTS care_task_per_draft ON care_tasks(draft) WHERE draft IS NOT NULL;
CREATE INDEX IF NOT EXISTS due_care_tasks ON care_tasks(due) WHERE outcome IS NULL;
