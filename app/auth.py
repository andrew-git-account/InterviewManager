import hashlib
import hmac
from functools import wraps

from flask import (
    Blueprint,
    abort,
    current_app,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_babel import lazy_gettext as _

from .db import get_db
from .i18n import _safe_next

ROLES = ("admin", "interviewer", "hr")

# Labels are lazy so they are translated at render time, in the active language.
ROLE_LABELS = {
    "admin": _("Admin"),
    "interviewer": _("Interviewer"),
    "hr": _("HR representative"),
}

# Endpoints reachable without signing in. /lang/<code> stays open for the login page switcher.
PUBLIC_ENDPOINTS = {"auth.login", "auth.site_password", "i18n.set_language", "static"}
# Endpoints reachable without the site password (SP-026): the password page itself, the language
# switch and the static files, so that the password page is styled and switchable.
SITE_PUBLIC_ENDPOINTS = {"auth.site_password", "i18n.set_language", "static"}
SITE_ACCESS_KEY = "site_access"

bp = Blueprint("auth", __name__)


def home_url(role):
    return url_for(f"main.{role}_home")


def _site_token(password):
    """What the session cookie holds as proof of the site password: a keyed hash, so that
    changing the password (or the secret key) revokes every earlier grant."""
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, ("site:" + password).encode(), hashlib.sha256).hexdigest()


def clear_session():
    """Forget the signed-in user but keep the site access (SP-026)."""
    token = session.get(SITE_ACCESS_KEY)
    session.clear()
    if token:
        session[SITE_ACCESS_KEY] = token


def require_site_access():
    """With SITE_PASSWORD set, every page needs the password first; unset means no gate."""
    password = current_app.config.get("SITE_PASSWORD")
    if not password or request.endpoint in SITE_PUBLIC_ENDPOINTS:
        return None
    if hmac.compare_digest(str(session.get(SITE_ACCESS_KEY, "")), _site_token(password)):
        return None
    if request.method == "GET":
        return redirect(url_for("auth.site_password", next=request.full_path.rstrip("?")))
    return redirect(url_for("auth.site_password"))


def load_current_user():
    """Load the signed-in user into g.user; drop sessions that point at a missing user."""
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        g.user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if g.user is None:
            clear_session()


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
            clear_session()
            session["user_id"] = user["id"]
            return redirect(home_url(user["role"]))
        return redirect(url_for("auth.login"))
    users = db.execute("SELECT id, name, role FROM users ORDER BY name").fetchall()
    return render_template("login.html", users=users)


@bp.route("/logout", methods=["POST"])
def logout():
    clear_session()
    return redirect(url_for("auth.login"))


@bp.route("/site-password", methods=["GET", "POST"])
def site_password():
    password = current_app.config.get("SITE_PASSWORD")
    target = request.values.get("next", "")
    if not password:
        return redirect(url_for("auth.login"))
    error = None
    if request.method == "POST":
        given = request.form.get("password", "")
        if given and hmac.compare_digest(given.encode(), password.encode()):
            session[SITE_ACCESS_KEY] = _site_token(password)
            return redirect(_safe_next(target) if target else url_for("auth.login"))
        error = _("Wrong password.")
    return render_template("site_password.html", error=error, target=target), (
        401 if error else 200
    )


def forbidden(_error):
    return render_template("403.html"), 403


def init_app(app):
    app.register_blueprint(bp)
    app.before_request(require_site_access)
    app.before_request(load_current_user)
    app.before_request(require_login)
    app.register_error_handler(403, forbidden)

    @app.context_processor
    def inject_user():
        return {"current_user": g.get("user"), "role_labels": ROLE_LABELS}
