"""HR works with candidates: adds them (SP-017) and arranges their interviews (SP-018).

A new candidate is an interview record with status ``new`` and no slot (see app/candidates.py).
Adding is done by hand, or with a prototype-only import button. Arranging finds the free slots for
the candidate's area and level and books one, which makes the record ``planned``.
"""

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from flask_babel import gettext as _

from . import clock, conduct, slots
from .admin import KINDS, list_catalog_items, localized_name
from .auth import role_required
from .availability import from_utc_text, to_utc_text, transaction
from .candidates import (
    STATUS_CANCELLED,
    STATUS_DONE,
    STATUS_LABELS,
    STATUS_NEW,
    STATUS_PLANNED,
)
from .db import get_db
from .i18n import date_local, time_local

bp = Blueprint("hr_candidates", __name__)


def _parse(db, form):
    """Read the add-candidate form: (values to show again, errors by field)."""
    values = {
        "name": (form.get("name") or "").strip(),
        "area": form.get("area", ""),
        "seniority": form.get("seniority", ""),
    }
    errors = {}
    if not values["name"]:
        errors["name"] = _("Name is required.")
    elif len(values["name"]) > slots.MAX_NAME_LENGTH:
        errors["name"] = _("Name must be at most %(max)d characters.", max=slots.MAX_NAME_LENGTH)
    if not slots.exists(db, "areas", values["area"]):
        errors["area"] = _("Select an area.")
    if not slots.exists(db, "seniority_levels", values["seniority"]):
        errors["seniority"] = _("Select a seniority level.")
    return values, errors


@bp.route("/hr/candidates/new", methods=["GET", "POST"])
@role_required("hr")
def new_candidate():
    db = get_db()
    values, errors = {"name": "", "area": "", "seniority": ""}, {}
    if request.method == "POST":
        values, errors = _parse(db, request.form)
        if not errors:
            db.execute(
                "INSERT INTO interviews (candidate_name, area_id, seniority_id, status,"
                " created_by_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    values["name"],
                    int(values["area"]),
                    int(values["seniority"]),
                    STATUS_NEW,
                    g.user["id"],
                    to_utc_text(clock.now()),
                ),
            )
            db.commit()
            flash(_("Candidate added: %(name)s.", name=values["name"]), "success")
            return redirect(url_for("main.hr_home", status=STATUS_NEW))
    return (
        render_template(
            "candidate_form.html",
            values=values,
            errors=errors,
            areas=list_catalog_items(db, KINDS["areas"]),
            levels=list_catalog_items(db, KINDS["seniority-levels"]),
        ),
        400 if errors else 200,
    )


@bp.post("/hr/candidates/import")
@role_required("hr")
def import_candidates():
    """Prototype only: importing from an external system is not built, so just say so."""
    flash(
        _(
            "Importing candidates from an external system is not available in this "
            "prototype. Please add candidates manually."
        ),
        "info",
    )
    return redirect(url_for("main.hr_home"))


# --- arranging an interview for a candidate (SP-018) --------------------------------------------


def _candidate(db, candidate_id):
    row = db.execute(
        "SELECT i.id, i.candidate_name, i.status, i.area_id, i.seniority_id,"
        " a.name_en AS area_en, a.name_pl AS area_pl,"
        " s.name_en AS level_en, s.name_pl AS level_pl,"
        " i.start_utc, i.end_utc, u.name AS interviewer"
        " FROM interviews i"
        " JOIN areas a ON a.id = i.area_id"
        " JOIN seniority_levels s ON s.id = i.seniority_id"
        " LEFT JOIN users u ON u.id = i.interviewer_id"
        " WHERE i.id = ?",
        (candidate_id,),
    ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "name": row["candidate_name"],
        "status": row["status"],
        "area_id": row["area_id"],
        "seniority_id": row["seniority_id"],
        "area": localized_name({"name_en": row["area_en"], "name_pl": row["area_pl"]}),
        "level": localized_name({"name_en": row["level_en"], "name_pl": row["level_pl"]}),
        "interviewer": row["interviewer"],
        "start": from_utc_text(row["start_utc"]) if row["start_utc"] else None,
        "end": from_utc_text(row["end_utc"]) if row["end_utc"] else None,
    }


def _not_new_message():
    return _("An interview can only be arranged for a new candidate.")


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


@bp.get("/hr/candidates/<int:candidate_id>/arrange")
@role_required("hr")
def arrange(candidate_id):
    """The free slots for a new candidate's area and level, with a duration to choose."""
    db = get_db()
    candidate = _candidate(db, candidate_id)
    if candidate is None:
        abort(404)
    if candidate["status"] != STATUS_NEW:
        flash(_not_new_message(), "error")
        return redirect(url_for("main.hr_home"))
    duration = request.args.get("duration", str(slots.DEFAULT_DURATION))
    error, found = None, None
    if slots.valid_duration(duration):
        found = slots.find_slots(db, candidate["area_id"], candidate["seniority_id"], int(duration))
    else:
        error = _("Select a duration.")
    return (
        render_template(
            "candidate_arrange.html",
            candidate=candidate,
            durations=slots.duration_options(),
            duration=duration,
            error=error,
            found=found,
        ),
        400 if error else 200,
    )


@bp.post("/hr/candidates/<int:candidate_id>/book")
@role_required("hr")
def book(candidate_id):
    """Book one of the free slots for a new candidate; the candidate becomes ``planned``.

    The search is repeated inside a write-locked transaction and only a slot it still returns is
    accepted, and only while the candidate is still ``new``: two bookings cannot take the same
    time, and one candidate cannot be booked twice.
    """
    db = get_db()
    candidate = _candidate(db, candidate_id)
    if candidate is None:
        abort(404)
    duration = request.form.get("duration", "")
    # Anything but a successful booking goes back to the arrange page, which shows the inline
    # error for a bad duration or the refreshed free slots.
    back = redirect(url_for("hr_candidates.arrange", candidate_id=candidate_id, duration=duration))
    if not slots.valid_duration(duration):
        return back
    minutes = int(duration)
    start = _parse_instant(request.form.get("start"))
    interviewer_id = request.form.get("interviewer", type=int)

    def work():
        status = db.execute(
            "SELECT status FROM interviews WHERE id = ?", (candidate_id,)
        ).fetchone()
        if status["status"] != STATUS_NEW:
            return "not_new", None
        for slot in slots.find_slots(db, candidate["area_id"], candidate["seniority_id"], minutes):
            if slot.interviewer_id == interviewer_id and slot.start == start:
                updated = db.execute(
                    "UPDATE interviews SET status = ?, interviewer_id = ?, booked_by_id = ?,"
                    " start_utc = ?, end_utc = ? WHERE id = ? AND status = ?",
                    (
                        STATUS_PLANNED,
                        slot.interviewer_id,
                        g.user["id"],
                        to_utc_text(slot.start),
                        to_utc_text(slot.end),
                        candidate_id,
                        STATUS_NEW,
                    ),
                )
                return ("booked", slot) if updated.rowcount == 1 else ("not_new", None)
        return "gone", None

    outcome, slot = (
        transaction(db, work) if start is not None and interviewer_id else ("gone", None)
    )
    if outcome == "booked":
        flash(_confirmation(slot, candidate["name"], minutes), "success")
        return redirect(url_for("main.hr_home", status=STATUS_PLANNED))
    if outcome == "not_new":
        flash(_not_new_message(), "error")
        return redirect(url_for("main.hr_home"))
    flash(_("That time is no longer available. Please choose another."), "error")
    return back


# --- cancelling (SP-023) ------------------------------------------------------------------------


def _already_cancelled_message():
    return _("This interview is already cancelled.")


@bp.route("/hr/candidates/<int:candidate_id>/cancel", methods=["GET", "POST"])
@role_required("hr")
def cancel(candidate_id):
    """Cancel a candidate's interview record from any status except ``cancelled``.

    GET asks for confirmation; POST cancels inside a write-locked transaction, so a double or a
    simultaneous submit cancels once and the other gets the "already cancelled" message. The
    record keeps its data; only the status changes, which frees the slot because every query that
    reads a slot looks at planned and done records only.
    """
    db = get_db()
    candidate = _candidate(db, candidate_id)
    if candidate is None:
        abort(404)
    if candidate["status"] == STATUS_CANCELLED:
        flash(_already_cancelled_message(), "error")
        return redirect(url_for("main.hr_home"))
    if request.method == "GET":
        return render_template(
            "candidate_cancel.html", candidate=candidate, status_labels=STATUS_LABELS
        )

    def work():
        updated = db.execute(
            "UPDATE interviews SET status = ? WHERE id = ? AND status <> ?",
            (STATUS_CANCELLED, candidate_id, STATUS_CANCELLED),
        )
        return updated.rowcount == 1

    if transaction(db, work):
        flash(_("Interview cancelled: %(candidate)s.", candidate=candidate["name"]), "success")
        return redirect(url_for("main.hr_home", status=STATUS_CANCELLED))
    flash(_already_cancelled_message(), "error")
    return redirect(url_for("main.hr_home"))


# --- reading the filled form (SP-024) -----------------------------------------------------------


@bp.get("/hr/candidates/<int:candidate_id>/form")
@role_required("hr")
def filled_form(candidate_id):
    """The filled interview form of a done interview, read-only (the same page as SP-021)."""
    db = get_db()
    candidate = _candidate(db, candidate_id)
    if candidate is None or candidate["status"] != STATUS_DONE:
        abort(404)
    interview = {**candidate, "candidate": candidate["name"]}
    return render_template(
        "filled_form.html",
        interview=interview,
        answers=conduct.read_answers(db, candidate_id),
        back_url=url_for("main.hr_home"),
        back_label=_("Back to the HR area"),
        interviewer=candidate["interviewer"],
    )
