from flask import Blueprint, g, redirect, render_template, request, url_for

from . import candidate_list, candidates, conduct
from .auth import home_url, role_required
from .availability import calendar_context
from .db import get_db

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    # The login guard has already redirected signed-out visitors.
    if g.user is None:
        return redirect(url_for("auth.login"))
    return redirect(home_url(g.user["role"]))


@bp.route("/admin")
@role_required("admin")
def admin_home():
    return render_template("admin.html")


@bp.route("/interviewer")
@role_required("interviewer")
def interviewer_home():
    return render_template(
        "interviewer.html",
        to_conduct=conduct.interviews_to_conduct(get_db(), g.user["id"]),
        conducted=conduct.conducted_interviews(get_db(), g.user["id"]),
        **calendar_context(),
    )


@bp.route("/hr")
@role_required("hr")
def hr_home():
    """The HR candidate list: tabs by status, chosen with ?status= (none means all)."""
    db = get_db()
    status = request.args.get("status") or None
    status_error = status is not None and status not in candidates.STATUSES
    counts = candidate_list.status_counts(db)
    return (
        render_template(
            "hr.html",
            statuses=candidates.STATUSES,
            status_labels=candidates.STATUS_LABELS,
            status=status,
            status_error=status_error,
            counts=counts,
            total=sum(counts.values()),
            candidates=None if status_error else candidate_list.list_candidates(db, status),
        ),
        400 if status_error else 200,
    )
