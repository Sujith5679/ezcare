CREATE TABLE IF NOT EXISTS conversation_actions(
    id TEXT PRIMARY KEY, conversation TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    session TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL, step TEXT NOT NULL, grant_json TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'ready' CHECK(state IN ('ready','running','done','cancelled','failed')),
    receipt TEXT, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS conversation_actions_expiry ON conversation_actions(expires);
CREATE INDEX IF NOT EXISTS conversation_actions_parent ON conversation_actions(conversation,revision);
CREATE TABLE IF NOT EXISTS chat_attachment_batches(
    session TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    id TEXT NOT NULL, fingerprint TEXT NOT NULL, credential_revision INTEGER, profile TEXT,
    conversation TEXT REFERENCES conversations(id) ON DELETE CASCADE, revision INTEGER,
    PRIMARY KEY(session,id)
);
CREATE TABLE IF NOT EXISTS chat_attachment_files(
    session TEXT NOT NULL, batch TEXT NOT NULL, position INTEGER NOT NULL, report TEXT NOT NULL,
    PRIMARY KEY(session,batch,position),
    FOREIGN KEY(session,batch) REFERENCES chat_attachment_batches(session,id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS recurring_care_tasks(
    id TEXT PRIMARY KEY, profile TEXT NOT NULL REFERENCES health_profiles(id),
    title TEXT NOT NULL, kind TEXT NOT NULL, interval_seconds INTEGER NOT NULL,
    next_due INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS scheduling_preferences(
    owner TEXT PRIMARY KEY REFERENCES users(id), enabled INTEGER NOT NULL DEFAULT 1,
    quiet_start INTEGER NOT NULL DEFAULT 22, quiet_end INTEGER NOT NULL DEFAULT 7
);
CREATE TABLE IF NOT EXISTS appointment_notices(
    booking TEXT NOT NULL REFERENCES booked_visits(id) ON DELETE CASCADE,
    starts INTEGER NOT NULL, PRIMARY KEY(booking,starts)
);
