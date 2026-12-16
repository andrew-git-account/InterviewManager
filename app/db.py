import sqlite3

from flask import current_app, g

SENIORITY_SEED = [("Senior", "Starszy"), ("Regular", "Średni"), ("Junior", "Młodszy")]
# The interview form entries (SP-019): (English, Polish) descriptions, in display order.
FORM_ENTRY_SEED = [
    ("Requirements description", "Opis wymagań"),
    ("Prioritisation", "Priorytetyzacja"),
    ("Process definition", "Definicja procesu"),
    ("Process description", "Opis procesu"),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _table_exists(db, name):
    row = db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,))
    return row.fetchone() is not None


def _drop_old_interviews(db):
    """SP-015: the interviews table before candidates had no status column.

    Existing data of the prototype may be thrown away, so instead of a migration the old table is
    dropped and then created again in the new shape by schema.sql. Nothing else is touched, and
    once the table has the status column this does nothing.
    """
    if _table_exists(db, "interviews"):
        columns = {row[1] for row in db.execute("PRAGMA table_info(interviews)")}
        if "status" not in columns:
            db.execute("DROP TABLE interviews")


def init_db():
    """Create tables if missing; seed the admin user and seniority levels once."""
    db = get_db()
    _drop_old_interviews(db)
    # Seniority levels are seeded only when their table is first created, so levels the admin
    # deleted do not come back on the next start.
    seed_seniority = not _table_exists(db, "seniority_levels")
    seed_form_entries = not _table_exists(db, "form_entries")  # same rule (SP-019)
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf-8"))
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        db.execute("INSERT INTO users (name, role) VALUES ('Admin', 'admin')")
    if seed_seniority:
        db.executemany(
            "INSERT INTO seniority_levels (name_en, name_pl, sort_order) VALUES (?, ?, ?)",
            [(en, pl, position) for position, (en, pl) in enumerate(SENIORITY_SEED, start=1)],
        )
    if seed_form_entries:
        db.executemany(
            "INSERT INTO form_entries (description_en, description_pl, sort_order)"
            " VALUES (?, ?, ?)",
            [(en, pl, position) for position, (en, pl) in enumerate(FORM_ENTRY_SEED, start=1)],
        )
    db.commit()


def init_app(app):
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()
