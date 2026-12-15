"""The list of scheduled interviews (SP-006), read-only, for HR and admin.

Only records with a slot (status planned or done) are listed; booking lives in
app/hr_candidates.py.
"""

import re
from datetime import UTC, date, datetime, time, timedelta

from flask import Blueprint, render_template, request
from flask_babel import gettext as _

from . import clock, slots
from .admin import KINDS, list_catalog_items, localized_name
from .auth import role_required
from .availability import from_utc_text, to_utc_text, zone
from .candidates import SCHEDULED_SQL
from .db import get_db

bp = Blueprint("interviews", __name__)


_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _parse_day(text):
    """A ``YYYY-MM-DD`` date, or None when the text is not a real calendar date."""
    if not _DATE.fullmatch(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _local_midnight_utc(day):
    """The UTC instant at which the given local day starts, or None when out of range."""
    try:
        return datetime.combine(day, time.min, tzinfo=zone()).astimezone(UTC)
    except OverflowError:
        return None


def parse_filters(db, args):
    """Read the list filters from the query string: (values to show again, errors by field)."""
    values = {
        "date_from": (args.get("date_from") or "").strip(),
        "date_to": (args.get("date_to") or "").strip(),
        "area": (args.get("area") or "").strip(),
        "interviewer": (args.get("interviewer") or "").strip(),
    }
    errors = {}
    days = {}
    for field in ("date_from", "date_to"):
        if values[field]:
            days[field] = _parse_day(values[field])
            if days[field] is None or _local_midnight_utc(days[field]) is None:
                errors[field] = _("Enter a valid date.")
    if not errors and len(days) == 2 and days["date_from"] > days["date_to"]:
        errors["date_to"] = _("The end date must not be before the start date.")
    if values["area"] and not slots.exists(db, "areas", values["area"]):
        errors["area"] = _("Select an area from the list.")
    if values["interviewer"]:
        known = (
            values["interviewer"].isdigit()
            and db.execute(
                "SELECT 1 FROM users WHERE id = ? AND role = 'interviewer'",
                (int(values["interviewer"]),),
            ).fetchone()
        )
        if not known:
            errors["interviewer"] = _("Select an interviewer from the list.")
    return values, errors


def _scheduled(db, values):
    """The interviews matching the (already validated) filters, earliest first."""
    where, params = [f"i.{SCHEDULED_SQL}"], []
    if values["date_from"]:
        where.append("i.start_utc >= ?")
        params.append(to_utc_text(_local_midnight_utc(_parse_day(values["date_from"]))))
    if values["date_to"]:
        # Inclusive: everything that starts before the next local midnight.
        after = _parse_day(values["date_to"]) + timedelta(days=1)
        limit = _local_midnight_utc(after) if after.year < 9999 else None
        if limit is not None:
            where.append("i.start_utc < ?")
            params.append(to_utc_text(limit))
    if values["area"]:
        where.append("i.area_id = ?")
        params.append(int(values["area"]))
    if values["interviewer"]:
        where.append("i.interviewer_id = ?")
        params.append(int(values["interviewer"]))
    rows = db.execute(
        "SELECT i.id, i.candidate_name, i.start_utc, i.end_utc,"
        " a.name_en AS area_en, a.name_pl AS area_pl,"
        " s.name_en AS level_en, s.name_pl AS level_pl,"
        " u.name AS interviewer, b.name AS booked_by"
        " FROM interviews i"
        " JOIN areas a ON a.id = i.area_id"
        " JOIN seniority_levels s ON s.id = i.seniority_id"
        " JOIN users u ON u.id = i.interviewer_id"
        " JOIN users b ON b.id = i.booked_by_id"
        + (" WHERE " + " AND ".join(where) if where else ""),
        params,
    ).fetchall()
    rows.sort(key=lambda row: (row["start_utc"], row["interviewer"].casefold(), row["id"]))
    now = clock.now()
    labels = dict(slots.duration_options())
    scheduled = []
    for row in rows:
        start, end = from_utc_text(row["start_utc"]), from_utc_text(row["end_utc"])
        minutes = int((end - start).total_seconds() // 60)
        scheduled.append(
            {
                "candidate": row["candidate_name"],
                "start": start,
                "end": end,
                "duration": labels.get(minutes) or _("%(minutes)d minutes", minutes=minutes),
                "area": localized_name({"name_en": row["area_en"], "name_pl": row["area_pl"]}),
                "level": localized_name({"name_en": row["level_en"], "name_pl": row["level_pl"]}),
                "interviewer": row["interviewer"],
                "booked_by": row["booked_by"],
                "past": end <= now,
            }
        )
    return scheduled


@bp.get("/interviews")
@role_required("hr", "admin")
def list_interviews():
    """Read-only list of every booked interview, for HR and admin."""
    db = get_db()
    values, errors = parse_filters(db, request.args)
    return (
        render_template(
            "interviews_list.html",
            values=values,
            errors=errors,
            # With an invalid filter no list is shown: it would pass for a filtered one.
            interviews=None if errors else _scheduled(db, values),
            filtered=any(values.values()),
            areas=list_catalog_items(db, KINDS["areas"]),
            interviewers=sorted(
                db.execute("SELECT id, name FROM users WHERE role = 'interviewer'").fetchall(),
                key=lambda row: row["name"].casefold(),
            ),
        ),
        400 if errors else 200,
    )
