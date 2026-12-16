"""The interviewer conducts an interview and closes it (SP-020); the filled form is read in SP-021.

The form has one block per entry of ``form_entries`` (SP-019): an optional rating 1 to 5 and an
optional comment. Closing stores one answer per entry and makes the interview ``done``, all inside
one write-locked transaction that re-checks that the interview is still ``planned`` and belongs to
the signed-in interviewer, so a double submit stores the answers once. Since SP-022 it can be done
at any time, also before the interview has started.
"""

import re

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from flask_babel import gettext as _

from . import interview_form
from .admin import localized_name
from .auth import role_required
from .availability import from_utc_text, transaction
from .candidates import STATUS_DONE, STATUS_PLANNED
from .db import get_db

bp = Blueprint("conduct", __name__)

MAX_COMMENT_LENGTH = 2000
RATINGS = (1, 2, 3, 4, 5)
_FIELD = re.compile(r"^(rating|comment)-(\d+)$")

_COLUMNS = (
    "i.id, i.candidate_name, i.status, i.start_utc, i.end_utc,"
    " a.name_en AS area_en, a.name_pl AS area_pl, s.name_en AS level_en, s.name_pl AS level_pl"
)
_FROM = (
    " FROM interviews i JOIN areas a ON a.id = i.area_id"
    " JOIN seniority_levels s ON s.id = i.seniority_id"
)


def _interview(row):
    start = from_utc_text(row["start_utc"])
    return {
        "id": row["id"],
        "candidate": row["candidate_name"],
        "status": row["status"],
        "area": localized_name({"name_en": row["area_en"], "name_pl": row["area_pl"]}),
        "level": localized_name({"name_en": row["level_en"], "name_pl": row["level_pl"]}),
        "start": start,
        "end": from_utc_text(row["end_utc"]),
    }


def interviews_to_conduct(db, user_id):
    """The signed-in interviewer's own planned interviews, earliest first (SP-020)."""
    rows = db.execute(
        f"SELECT {_COLUMNS}{_FROM} WHERE i.interviewer_id = ? AND i.status = ?"
        " ORDER BY i.start_utc, i.id",
        (user_id, STATUS_PLANNED),
    ).fetchall()
    return [_interview(row) for row in rows]


def _own_interview(db, interview_id):
    """The signed-in interviewer's interview, or 404 for an unknown one or another's."""
    row = db.execute(
        f"SELECT {_COLUMNS}{_FROM} WHERE i.id = ? AND i.interviewer_id = ?",
        (interview_id, g.user["id"]),
    ).fetchone()
    if row is None:
        abort(404)
    return _interview(row)


def _blocked(interview):
    """The reason why this interview cannot be conducted now, or None."""
    if interview["status"] != STATUS_PLANNED:
        return _("Only a planned interview can be conducted.")
    return None


def _parse(entries, form):
    """The submitted answers as ``{entry id: (rating or None, comment or None)}`` and the errors.

    ``errors`` maps an entry id to ``{"rating": message, "comment": message}``; the key ``None``
    holds a general message (a field for an entry that does not exist).
    """
    known = {entry["id"] for entry in entries}
    errors = {}
    for key in form:
        match = _FIELD.match(key)
        if match and int(match.group(2)) not in known:
            errors[None] = _("The form contains an unknown entry.")
    answers, values = {}, {}
    for entry in entries:
        rating_text = form.get(f"rating-{entry['id']}", "").strip()
        comment = form.get(f"comment-{entry['id']}", "").strip()
        values[entry["id"]] = {
            "rating": rating_text,
            "comment": form.get(f"comment-{entry['id']}", ""),
        }
        rating = None
        if rating_text:
            if rating_text in {str(r) for r in RATINGS}:
                rating = int(rating_text)
            else:
                errors.setdefault(entry["id"], {})["rating"] = _("Select a rating from 1 to 5.")
        if len(comment) > MAX_COMMENT_LENGTH:
            errors.setdefault(entry["id"], {})["comment"] = _(
                "Comment must be at most %(max)d characters.", max=MAX_COMMENT_LENGTH
            )
        answers[entry["id"]] = (rating, comment or None)
    return answers, values, errors


def _render_form(interview, entries, values, errors):
    return render_template(
        "conduct.html",
        interview=interview,
        entries=entries,
        ratings=RATINGS,
        values=values,
        errors=errors,
        max_comment=MAX_COMMENT_LENGTH,
    )


@bp.route("/interviewer/interviews/<int:interview_id>/conduct", methods=["GET", "POST"])
@role_required("interviewer")
def conduct(interview_id):
    db = get_db()
    interview = _own_interview(db, interview_id)
    reason = _blocked(interview)
    if reason:
        flash(reason, "error")
        return redirect(url_for("main.interviewer_home"))
    entries = interview_form.list_entries(db)
    if request.method == "GET":
        values = {entry["id"]: {"rating": "", "comment": ""} for entry in entries}
        return _render_form(interview, entries, values, {})
    answers, values, errors = _parse(entries, request.form)
    if errors:
        return _render_form(interview, entries, values, errors), 400

    def work():
        # Everything is checked again now that the write lock is held.
        row = db.execute(
            f"SELECT {_COLUMNS}{_FROM} WHERE i.id = ? AND i.interviewer_id = ?",
            (interview_id, g.user["id"]),
        ).fetchone()
        current = _interview(row)
        reason = _blocked(current)
        if reason:
            return reason
        closed = db.execute(
            "UPDATE interviews SET status = ? WHERE id = ? AND status = ? AND interviewer_id = ?",
            (STATUS_DONE, interview_id, STATUS_PLANNED, g.user["id"]),
        )
        if closed.rowcount != 1:
            return _("Only a planned interview can be conducted.")
        db.executemany(
            "INSERT INTO interview_answers (interview_id, entry_id, rating, comment)"
            " VALUES (?, ?, ?, ?)",
            [
                (interview_id, entry_id, rating, comment)
                for entry_id, (rating, comment) in answers.items()
            ],
        )
        return None

    reason = transaction(db, work)
    if reason:
        flash(reason, "error")
    else:
        flash(_("Interview closed: %(candidate)s.", candidate=interview["candidate"]), "success")
    return redirect(url_for("main.interviewer_home"))


# --- reading the filled form (SP-021) -----------------------------------------------------------


def conducted_interviews(db, user_id):
    """The signed-in interviewer's own done interviews, newest first (SP-021)."""
    rows = db.execute(
        f"SELECT {_COLUMNS}{_FROM} WHERE i.interviewer_id = ? AND i.status = ?"
        " ORDER BY i.start_utc DESC, i.id DESC",
        (user_id, STATUS_DONE),
    ).fetchall()
    return [_interview(row) for row in rows]


def read_answers(db, interview_id):
    """The stored answers of an interview in form order, with the description in the active
    language (shared by the interviewer's page, SP-021, and the HR page, SP-024)."""
    rows = db.execute(
        "SELECT e.description_en, e.description_pl, a.rating, a.comment"
        " FROM interview_answers a JOIN form_entries e ON e.id = a.entry_id"
        " WHERE a.interview_id = ? ORDER BY e.sort_order, e.id",
        (interview_id,),
    ).fetchall()
    return [
        {
            "description": interview_form.localized_description(row),
            "rating": row["rating"],
            "comment": row["comment"],
        }
        for row in rows
    ]


@bp.get("/interviewer/interviews/<int:interview_id>/form")
@role_required("interviewer")
def filled_form(interview_id):
    """The answers of a closed interview, read-only; only the interviewer's own done ones."""
    db = get_db()
    interview = _own_interview(db, interview_id)
    if interview["status"] != STATUS_DONE:
        abort(404)
    return render_template(
        "filled_form.html",
        interview=interview,
        answers=read_answers(db, interview_id),
        back_url=url_for("main.interviewer_home"),
        back_label=_("Back to the interviewer area"),
        interviewer=None,
    )
