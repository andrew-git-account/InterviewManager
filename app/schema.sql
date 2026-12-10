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

-- Booked interviews (SP-011). Every reference uses the default NO ACTION, so a user, area or
-- seniority level that an interview points at cannot be deleted (SP-002 and SP-003 rely on the
-- IntegrityError). The duration is end_utc - start_utc.
CREATE TABLE IF NOT EXISTS interviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_name TEXT NOT NULL,
    interviewer_id INTEGER NOT NULL REFERENCES users(id),
    booked_by_id INTEGER NOT NULL REFERENCES users(id),
    area_id INTEGER NOT NULL REFERENCES areas(id),
    seniority_id INTEGER NOT NULL REFERENCES seniority_levels(id),
    start_utc TEXT NOT NULL,
    end_utc TEXT NOT NULL,
    CHECK (end_utc > start_utc)
);

CREATE INDEX IF NOT EXISTS idx_interviews_interviewer_start ON interviews (interviewer_id, start_utc);
