from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from babel.dates import format_date, format_datetime, format_time
from flask import Blueprint, abort, current_app, redirect, request
from flask_babel import Babel, get_locale

LANGUAGES = ("pl", "en")
DEFAULT_LANGUAGE = "pl"
COOKIE_NAME = "lang"
COOKIE_MAX_AGE = 60 * 60 * 24 * 365

DATETIME_PATTERNS = {"pl": "dd.MM.yyyy HH:mm", "en": "MMM d, yyyy h:mm a"}
DATE_PATTERNS = {"pl": "dd.MM.yyyy", "en": "MMM d, yyyy"}
TIME_PATTERNS = {"pl": "HH:mm", "en": "h:mm a"}

babel = Babel()
bp = Blueprint("i18n", __name__)


def select_locale():
    """Cookie choice if valid, otherwise Polish (Accept-Language is deliberately ignored)."""
    lang = request.cookies.get(COOKIE_NAME)
    return lang if lang in LANGUAGES else DEFAULT_LANGUAGE


def _local(value):
    """Convert a datetime (naive values are taken as UTC) to the configured time zone."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(ZoneInfo(current_app.config["TIMEZONE"]))


def datetime_local(value: datetime) -> str:
    locale = str(get_locale())
    return format_datetime(_local(value), format=DATETIME_PATTERNS[locale], locale=locale)


def date_local(value: datetime) -> str:
    locale = str(get_locale())
    return format_date(_local(value), format=DATE_PATTERNS[locale], locale=locale)


def time_local(value: datetime) -> str:
    locale = str(get_locale())
    return format_time(_local(value), format=TIME_PATTERNS[locale], locale=locale)


def _safe_next(target):
    """Only allow local absolute paths, to avoid an open redirect."""
    if target and target.startswith("/") and not target.startswith(("//", "/\\")):
        return target
    return "/"


@bp.route("/lang/<code>")
def set_language(code):
    if code not in LANGUAGES:
        abort(404)
    response = redirect(_safe_next(request.args.get("next")))
    response.set_cookie(COOKIE_NAME, code, max_age=COOKIE_MAX_AGE, samesite="Lax")
    return response


def init_app(app):
    app.config.setdefault("BABEL_DEFAULT_LOCALE", DEFAULT_LANGUAGE)
    babel.init_app(app, locale_selector=select_locale)
    app.register_blueprint(bp)
    app.jinja_env.filters["datetime_local"] = datetime_local
    app.jinja_env.filters["date_local"] = date_local
    app.jinja_env.filters["time_local"] = time_local

    @app.context_processor
    def inject_language():
        return {"current_lang": str(get_locale()), "languages": LANGUAGES}
