"""Interviews: booking (SP-011) and the list of scheduled interviews (SP-006).

Booking is the Book button next to every slot found by the HR search.

Booking runs the SP-005 search again inside a write-locked transaction and accepts only a slot
that the search returns, so search and booking always apply the same rules (qualification, grid,
range, availability window, no overlap with a booked interview) and two bookings cannot both
take the same time.
"""

import re
from datetime import UTC, date, datetime, time, timedelta

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from flask_babel import gettext as _

from . import clock, slots
from .admin import KINDS, list_catalog_items, localized_name
from .auth import role_required
from .availability import from_utc_text, to_utc_text, transaction, zone
from .db import get_db
from .i18n import date_local, time_local

bp = Blueprint("interviews", __name__)


def _parse_instant(text):
    try:
        return from_utc_text(text or "")
    except ValueError:
        return None


def _confirmation(slot, candidate, minutes):
    return _(
        "Interview booked: %(candidate)s with %(interviewer)s on %(date)s, "
        "%(start)s – %(end)s (%(duration)s).",
        candidate=candidate,
        interviewer=slot.interviewer_name,
        date=date_local(slot.start),
        start=time_local(slot.start),
        end=time_local(slot.end),
        duration=dict(slots.duration_options())[minutes],
    )


@bp.post("/hr/book")
@role_required("hr")
def book():
    db = get_db()
    values, errors = slots.parse_search(db, request.form)
    # Both outcomes go back to the same search: invalid input shows the form errors there,
    # anything else shows the refreshed results.
    back = redirect(
        url_for(
            "main.hr_home",
            name=values["name"],
            area=values["area"],
            seniority=values["seniority"],
            duration=values["duration"],
        )
    )
    if errors:
        return back
    minutes = int(values["duration"])
    start = _parse_instant(request.form.get("start"))
    interviewer_id = request.form.get("interviewer", type=int)

    def work():
        for slot in slots.find_slots(db, int(values["area"]), int(values["seniority"]), minutes):
            if slot.interviewer_id == interviewer_id and slot.start == start:
                db.execute(
                    "INSERT INTO interviews (candidate_name, interviewer_id, booked_by_id,"
                    " area_id, seniority_id, start_utc, end_utc) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        values["name"],
                        slot.interviewer_id,
                        g.user["id"],
                        int(values["area"]),
                        int(values["seniority"]),
                        slot.start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        slot.end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    ),
                )
                return slot
        return None

    booked = transaction(db, work) if start is not None and interviewer_id else None
    if booked is None:
        flash(_("That time is no longer available. Please choose another."), "error")
    else:
        flash(_confirmation(booked, values["name"], minutes), "success")
    return back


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
    where, params = [], []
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
