CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'interviewer', 'hr'))
);

-- Later tables that refer to areas or seniority_levels must declare a FOREIGN KEY to them
-- (default NO ACTION): the delete screens rely on the resulting IntegrityError to refuse
-- deleting an item that is in use.
CREATE TABLE IF NOT EXISTS areas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name_en TEXT NOT NULL UNIQUE,
    name_pl TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS seniority_levels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name_en TEXT NOT NULL UNIQUE,
    name_pl TEXT NOT NULL UNIQUE,
    sort_order INTEGER NOT NULL
);

-- What an interviewer can interview: one row per (area, seniority) pair. Deleting the user
-- removes their rows; areas and seniority levels use the default NO ACTION, so an item that
-- is in use cannot be deleted.
CREATE TABLE IF NOT EXISTS interviewer_qualifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    area_id INTEGER NOT NULL REFERENCES areas(id),
    seniority_id INTEGER NOT NULL REFERENCES seniority_levels(id),
    UNIQUE (user_id, area_id, seniority_id)
);

-- Backstop for the case-insensitive name check done in Python (NOCASE covers ASCII only).
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_name_nocase ON users (name COLLATE NOCASE);

-- Later tables that point at users (availability windows, interviews) must declare a FOREIGN
-- KEY to users(id) with the default NO ACTION: deleting a user and changing an interviewer's
-- role are refused while such rows exist, found by inspecting the schema (see app/users.py).

-- Times when an interviewer can conduct interviews, stored as UTC instants ("YYYY-MM-DDTHH:MM:SSZ",
-- so text comparison orders them correctly). The default NO ACTION foreign key is what makes the
-- SP-003 rules refuse deleting a user, or changing an interviewer's role, while windows exist.
CREATE TABLE IF NOT EXISTS availability_windows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    start_utc TEXT NOT NULL,
    end_utc TEXT NOT NULL,
    CHECK (end_utc > start_utc)
);

CREATE INDEX IF NOT EXISTS idx_availability_user_start ON availability_windows (user_id, start_utc);

-- Interview records, which are also the candidates (SP-011, SP-015). A record starts as "new" (no
-- interview arranged: the four slot fields are NULL) and becomes "planned" when a slot is booked;
-- "done" and "cancelled" are set by later stories. The slot fields are all set or all empty, and
-- planned and done records always have them. Every reference uses the default NO ACTION, so a
-- user, area or seniority level that a record points at cannot be deleted (SP-002 and SP-003 rely
-- on the IntegrityError). The duration is end_utc - start_utc. The status values are also listed in
-- app/candidates.py.
CREATE TABLE IF NOT EXISTS interviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_name TEXT NOT NULL,
    area_id INTEGER NOT NULL REFERENCES areas(id),
    seniority_id INTEGER NOT NULL REFERENCES seniority_levels(id),
    status TEXT NOT NULL CHECK (status IN ('new', 'planned', 'done', 'cancelled')),
    created_by_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    interviewer_id INTEGER REFERENCES users(id),
    booked_by_id INTEGER REFERENCES users(id),
    start_utc TEXT,
    end_utc TEXT,
    CHECK (end_utc > start_utc),
    CHECK (
        (interviewer_id IS NULL AND booked_by_id IS NULL AND start_utc IS NULL AND end_utc IS NULL)
        OR (interviewer_id IS NOT NULL AND booked_by_id IS NOT NULL
            AND start_utc IS NOT NULL AND end_utc IS NOT NULL)
    ),
    CHECK (status <> 'new' OR start_utc IS NULL),
    CHECK (status NOT IN ('planned', 'done') OR start_utc IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_interviews_interviewer_start ON interviews (interviewer_id, start_utc);
CREATE INDEX IF NOT EXISTS idx_interviews_status ON interviews (status);

-- The interview form (SP-019): a fixed list of entries the interviewer answers when conducting an
-- interview. An entry has only a description, in both languages (seeded once, see app/db.py; no
-- screen edits them yet). An answer is one row per entry and interview, written when the interview
-- is closed (SP-020): an optional rating (an integer 1 to 5) and an optional comment. Both
-- references use the default NO ACTION, so an entry or interview that has answers cannot be deleted.
CREATE TABLE IF NOT EXISTS form_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    description_en TEXT NOT NULL CHECK (trim(description_en) <> ''),
    description_pl TEXT NOT NULL CHECK (trim(description_pl) <> ''),
    sort_order INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS interview_answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    interview_id INTEGER NOT NULL REFERENCES interviews(id),
    entry_id INTEGER NOT NULL REFERENCES form_entries(id),
    rating INTEGER CHECK (rating IS NULL OR (typeof(rating) = 'integer' AND rating BETWEEN 1 AND 5)),
    comment TEXT,
    UNIQUE (interview_id, entry_id)
);
