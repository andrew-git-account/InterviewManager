from functools import wraps

from flask import Blueprint, abort, g, redirect, render_template, request, session, url_for
from flask_babel import lazy_gettext as _

from .db import get_db

ROLES = ("admin", "interviewer", "hr")

# Labels are lazy so they are translated at render time, in the active language.
ROLE_LABELS = {
    "admin": _("Admin"),
    "interviewer": _("Interviewer"),
    "hr": _("HR representative"),
}

# Endpoints reachable without signing in. /lang/<code> stays open for the login page switcher.
PUBLIC_ENDPOINTS = {"auth.login", "i18n.set_language", "static"}

bp = Blueprint("auth", __name__)


def home_url(role):
    return url_for(f"main.{role}_home")


def load_current_user():
    """Load the signed-in user into g.user; drop sessions that point at a missing user."""
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        g.user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if g.user is None:
            session.clear()


def require_login():
    if request.endpoint not in PUBLIC_ENDPOINTS and g.user is None:
        return redirect(url_for("auth.login"))
    return None


def require_admin():
    """Blueprint-level guard for the admin screens; signed-out visitors never get this far."""
    if g.user is None or g.user["role"] != "admin":
        abort(403)


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None or g.user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


@bp.route("/login", methods=["GET", "POST"])
def login():
    db = get_db()
    if request.method == "POST":
        user = db.execute(
            "SELECT id, role FROM users WHERE id = ?", (request.form.get("user_id", type=int),)
        ).fetchone()
        if user is not None:
            session.clear()
            session["user_id"] = user["id"]
            return redirect(home_url(user["role"]))
        return redirect(url_for("auth.login"))
    users = db.execute("SELECT id, name, role FROM users ORDER BY name").fetchall()
    return render_template("login.html", users=users)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


def forbidden(_error):
    return render_template("403.html"), 403


def init_app(app):
    app.register_blueprint(bp)
    app.before_request(load_current_user)
    app.before_request(require_login)
    app.register_error_handler(403, forbidden)

    @app.context_processor
    def inject_user():
        return {"current_user": g.get("user"), "role_labels": ROLE_LABELS}
