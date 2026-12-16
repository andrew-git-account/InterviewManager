"""The interview form (SP-019): the fixed list of entries the interviewer answers (SP-020)."""

from flask_babel import get_locale


def localized_description(row):
    """The entry's description in the active UI language."""
    return row["description_pl"] if str(get_locale()) == "pl" else row["description_en"]


def list_entries(db):
    """The form entries in display order, as dicts with ``id`` and the localized ``description``."""
    rows = db.execute(
        "SELECT id, description_en, description_pl FROM form_entries ORDER BY sort_order, id"
    ).fetchall()
    return [{"id": row["id"], "description": localized_description(row)} for row in rows]
