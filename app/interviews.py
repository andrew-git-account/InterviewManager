"""Booking an interview (SP-011): the Book button next to every slot found by the HR search.

Booking runs the SP-005 search again inside a write-locked transaction and accepts only a slot
that the search returns, so search and booking always apply the same rules (qualification, grid,
range, availability window, no overlap with a booked interview) and two bookings cannot both
take the same time.
"""

from flask import Blueprint, abort, flash, g, redirect, request, url_for
from flask_babel import gettext as _

from . import slots
from .availability import from_utc_text, transaction
from .db import get_db
from .i18n import date_local, time_local

bp = Blueprint("interviews", __name__)


@bp.before_request
def _only_hr():
    if g.user is None or g.user["role"] != "hr":
        abort(403)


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
