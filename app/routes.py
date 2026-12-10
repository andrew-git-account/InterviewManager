from flask import Blueprint, g, redirect, render_template, url_for

from .auth import home_url, role_required
from .availability import calendar_context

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
    return render_template("hr.html")
