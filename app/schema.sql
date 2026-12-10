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
