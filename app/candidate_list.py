"""Reading the candidates (interview records) for the HR list (SP-016)."""

from .admin import localized_name
from .availability import from_utc_text
from .candidates import STATUSES


def status_counts(db):
    """The number of records in each status (zero for a status without records)."""
    counts = dict.fromkeys(STATUSES, 0)
    for row in db.execute("SELECT status, COUNT(*) AS n FROM interviews GROUP BY status"):
        counts[row["status"]] = row["n"]
    return counts


def list_candidates(db, status=None):
    """The records of one status (or of all), newest added first, ready for display.

    A record without a slot (a new candidate) has no interviewer, start or end.
    """
    rows = db.execute(
        "SELECT i.id, i.candidate_name, i.status, i.start_utc, i.end_utc,"
        " a.name_en AS area_en, a.name_pl AS area_pl,"
        " s.name_en AS level_en, s.name_pl AS level_pl,"
        " u.name AS interviewer"
        " FROM interviews i"
        " JOIN areas a ON a.id = i.area_id"
        " JOIN seniority_levels s ON s.id = i.seniority_id"
        " LEFT JOIN users u ON u.id = i.interviewer_id"
        + (" WHERE i.status = ?" if status else "")
        + " ORDER BY i.created_at DESC, i.id DESC",
        (status,) if status else (),
    ).fetchall()
    return [
        {
            "id": row["id"],
            "name": row["candidate_name"],
            "status": row["status"],
            "area": localized_name({"name_en": row["area_en"], "name_pl": row["area_pl"]}),
            "level": localized_name({"name_en": row["level_en"], "name_pl": row["level_pl"]}),
            "interviewer": row["interviewer"],
            "start": from_utc_text(row["start_utc"]) if row["start_utc"] else None,
            "end": from_utc_text(row["end_utc"]) if row["end_utc"] else None,
        }
        for row in rows
    ]
