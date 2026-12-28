CREATE TABLE IF NOT EXISTS health_profiles (
  id TEXT PRIMARY KEY,
  owner TEXT NOT NULL REFERENCES users(id),
  name TEXT NOT NULL,
  relationship TEXT NOT NULL,
  year_of_birth INTEGER,
  allergies TEXT NOT NULL DEFAULT '',
  preferred_doctor TEXT REFERENCES users(id),
  created INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS health_owner ON health_profiles(owner);
CREATE TABLE IF NOT EXISTS caregiver_grants (
  profile TEXT NOT NULL REFERENCES health_profiles(id),
  caregiver TEXT NOT NULL REFERENCES users(id),
  permission TEXT NOT NULL CHECK(permission IN ('read','manage')),
  active INTEGER NOT NULL DEFAULT 1,
  updated INTEGER NOT NULL DEFAULT (unixepoch()),
  PRIMARY KEY(profile, caregiver)
);
CREATE TABLE IF NOT EXISTS professional_profiles (
  doctor TEXT PRIMARY KEY REFERENCES users(id),
  qualification TEXT NOT NULL DEFAULT '',
  specialty TEXT NOT NULL DEFAULT '',
  registration TEXT NOT NULL DEFAULT '',
  authority TEXT NOT NULL DEFAULT '',
  affiliation TEXT NOT NULL DEFAULT '',
  preferences TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','verified','rejected','demo')),
  revision INTEGER NOT NULL DEFAULT 1,
  review_note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS credential_reviews (
  doctor TEXT NOT NULL REFERENCES users(id),
  revision INTEGER NOT NULL,
  decision TEXT NOT NULL CHECK(decision IN ('verified','rejected')),
  reference TEXT NOT NULL,
  reviewed INTEGER NOT NULL DEFAULT (unixepoch()),
  PRIMARY KEY(doctor, revision)
);
CREATE TABLE IF NOT EXISTS care_requests (
  id TEXT PRIMARY KEY,
  profile TEXT NOT NULL REFERENCES health_profiles(id),
  doctor TEXT NOT NULL REFERENCES users(id),
  reason TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('pending','accepted','declined','revoked')),
  scopes TEXT NOT NULL DEFAULT '[]',
  created INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE UNIQUE INDEX IF NOT EXISTS active_care_request ON care_requests(profile, doctor)
  WHERE state IN ('pending','accepted');
CREATE INDEX IF NOT EXISTS doctor_care_requests ON care_requests(doctor, state);
CREATE TABLE IF NOT EXISTS consultation_slots (
  id TEXT PRIMARY KEY,
  doctor TEXT NOT NULL REFERENCES users(id),
  starts INTEGER NOT NULL,
  ends INTEGER NOT NULL CHECK(ends>starts),
  mode TEXT NOT NULL,
  open INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS slots_by_doctor ON consultation_slots(doctor,starts);
CREATE TABLE IF NOT EXISTS booked_visits (
  id TEXT PRIMARY KEY,
  care TEXT NOT NULL REFERENCES care_requests(id),
  slot TEXT NOT NULL REFERENCES consultation_slots(id),
  status TEXT NOT NULL CHECK(status IN ('booked','cancelled','completed')),
  updated INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE UNIQUE INDEX IF NOT EXISTS one_booking_per_slot ON booked_visits(slot) WHERE status='booked';
CREATE INDEX IF NOT EXISTS visits_by_care ON booked_visits(care);
CREATE TABLE IF NOT EXISTS tracked_health (
  id TEXT PRIMARY KEY,
  profile TEXT NOT NULL REFERENCES health_profiles(id),
  actor TEXT NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL,
  value TEXT NOT NULL,
  unit TEXT NOT NULL,
  observed INTEGER NOT NULL,
  note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS tracked_by_subject ON tracked_health(profile,observed);
CREATE TABLE IF NOT EXISTS symptom_intakes (
  id TEXT PRIMARY KEY,
  profile TEXT NOT NULL REFERENCES health_profiles(id),
  description TEXT NOT NULL,
  duration TEXT NOT NULL,
  severity INTEGER NOT NULL,
  urgent INTEGER NOT NULL,
  created INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS intake_by_subject ON symptom_intakes(profile,created);
CREATE TABLE IF NOT EXISTS clinical_drafts (
  id TEXT PRIMARY KEY,
  care TEXT NOT NULL REFERENCES care_requests(id),
  kind TEXT NOT NULL CHECK(kind IN ('summary','care_plan','followup')),
  body TEXT NOT NULL,
  origin TEXT NOT NULL,
  revision INTEGER NOT NULL DEFAULT 1,
  state TEXT NOT NULL DEFAULT 'draft' CHECK(state IN ('draft','approved','rejected','clarification')),
  review_note TEXT NOT NULL DEFAULT '',
  due INTEGER,
  approved_at INTEGER,
  acknowledgement INTEGER,
  doctor_visible INTEGER NOT NULL DEFAULT 1,
  created INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS drafts_by_care ON clinical_drafts(care,state);
CREATE TABLE IF NOT EXISTS reminders (
  id TEXT PRIMARY KEY,
  profile TEXT NOT NULL REFERENCES health_profiles(id),
  title TEXT NOT NULL,
  due INTEGER NOT NULL,
  completed INTEGER NOT NULL DEFAULT 0,
  reminded INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS notifications (
  id TEXT PRIMARY KEY,
  recipient TEXT NOT NULL REFERENCES users(id),
  body TEXT NOT NULL,
  page TEXT NOT NULL,
  created INTEGER NOT NULL DEFAULT (unixepoch()),
  read INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS notifications_by_recipient ON notifications(recipient,created);
CREATE TABLE IF NOT EXISTS guest_reports (
  id TEXT PRIMARY KEY,
  session TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  label TEXT NOT NULL,
  extraction TEXT NOT NULL,
  mime TEXT NOT NULL,
  body BLOB NOT NULL,
  expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS guest_measurements (
  id TEXT PRIMARY KEY,
  session TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, value TEXT NOT NULL, unit TEXT NOT NULL, observed INTEGER NOT NULL,
  note TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS guest_measurement_owner ON guest_measurements(session,observed);
