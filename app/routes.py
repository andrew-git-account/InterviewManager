from flask import Blueprint, g, redirect, render_template, request, url_for

from . import slots
from .admin import KINDS, list_catalog_items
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
    return render_template("interviewer.html", **calendar_context())


@bp.route("/hr")
@role_required("hr")
def hr_home():
    db = get_db()
    areas = list_catalog_items(db, KINDS["areas"])
    levels = list_catalog_items(db, KINDS["seniority-levels"])
    values = {"name": "", "area": "", "seniority": "", "duration": str(slots.DEFAULT_DURATION)}
    errors, found = {}, None
    # The search form is submitted with GET and always carries "name"; that marks a search.
    if "name" in request.args:
        values, errors = slots.parse_search(db, request.args)
        if not errors:
            found = slots.find_slots(
                db, int(values["area"]), int(values["seniority"]), int(values["duration"])
            )
    return (
        render_template(
            "hr.html",
            areas=areas,
            levels=levels,
            durations=slots.duration_options(),
            values=values,
            errors=errors,
            found=found,
        ),
        400 if errors else 200,
    )
