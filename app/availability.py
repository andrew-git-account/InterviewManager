"""Interviewer availability windows (SP-004): JSON endpoints behind the calendar on /interviewer.

Windows are stored as UTC instants. The calendar works with wall-clock times in the configured
time zone, written without an offset ("2026-12-14T10:00:00"); this module is the only place that
converts between the two, so daylight saving never reaches the browser.
"""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, current_app, g, jsonify, request
from flask_babel import gettext as _

from . import clock
from .db import get_db

bp = Blueprint("availability", __name__, url_prefix="/interviewer/availability")

STEP_MINUTES = 30
MIN_LENGTH = timedelta(hours=1)
RANGE_DAYS = 14  # today and the 13 days after it

_UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
_LOCAL_FORMAT = "%Y-%m-%dT%H:%M:%S"


class Refused(Exception):
    """A request that breaks a rule; the message is already translated."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def zone() -> ZoneInfo:
    return ZoneInfo(current_app.config["TIMEZONE"])


def today_local() -> date:
    return clock.now().astimezone(zone()).date()


def range_bounds() -> tuple[date, date]:
    """First day of the editable range and the day after its last day."""
    first = today_local()
    return first, first + timedelta(days=RANGE_DAYS)


def to_utc_text(value: datetime) -> str:
    return value.astimezone(UTC).strftime(_UTC_FORMAT)


def from_utc_text(text: str) -> datetime:
    return datetime.strptime(text, _UTC_FORMAT).replace(tzinfo=UTC)


def to_local_text(text: str) -> str:
    """A stored UTC instant as the wall-clock string the calendar uses."""
    return from_utc_text(text).astimezone(zone()).strftime(_LOCAL_FORMAT)


def parse_wall_clock(value) -> datetime:
    """Wall-clock text in the configured zone -> aware datetime; refuses anything else."""
    invalid = Refused(_("The calendar sent a time that could not be read."))
    if not isinstance(value, str):
        raise invalid
    try:
        naive = datetime.fromisoformat(value)
    except ValueError:
        raise invalid from None
    if naive.tzinfo is not None:
        raise invalid
    aware = naive.replace(tzinfo=zone())
    # A wall-clock time skipped by the clock change (02:30 on the spring-forward day) does not
    # survive a round trip through UTC.
    if aware.astimezone(UTC).astimezone(zone()).replace(tzinfo=None) != naive:
        raise Refused(_("That time does not exist on the day the clocks change."))
    return aware


def validate_range(start: datetime, end: datetime):
    """Check the rules for a window the interviewer wants to have (not for existing ones)."""
    for value in (start, end):
        if value.second or value.microsecond or value.minute % STEP_MINUTES:
            raise Refused(_("Times must be on the hour or half hour."))
    if end <= start:
        raise Refused(_("The window must end after it starts."))
    midnight = datetime.combine(start.date() + timedelta(days=1), datetime.min.time())
    if end.replace(tzinfo=None) > midnight:
        raise Refused(_("A window must stay within one day."))
    if end.astimezone(UTC) - start.astimezone(UTC) < MIN_LENGTH:
        raise Refused(_("A window must be at least 1 hour long."))
    if start.astimezone(UTC) < clock.now():
        raise Refused(_("A window cannot start in the past."))
    first, after_last = range_bounds()
    if not first <= start.date() < after_last:
        raise Refused(_("A window must be within the next two weeks."))


def _body() -> tuple[datetime, datetime]:
    if not request.is_json:
        raise Refused(_("The request must be sent as JSON."), 415)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise Refused(_("The calendar sent a time that could not be read."))
    start = parse_wall_clock(data.get("start"))
    end = parse_wall_clock(data.get("end"))
    validate_range(start, end)
    return start, end


def _started(start_utc_text: str) -> bool:
    return from_utc_text(start_utc_text) < clock.now()


def _own_window(db, window_id):
    row = db.execute(
        "SELECT id, start_utc, end_utc FROM availability_windows WHERE id = ? AND user_id = ?",
        (window_id, g.user["id"]),
    ).fetchone()
    if row is None:
        raise Refused(_("This availability window does not exist."), 404)
    return row


def _store_merged(db, start_text: str, end_text: str) -> int:
    """Insert the window, folding in every window of this interviewer it overlaps or touches."""
    touching = db.execute(
        "SELECT id, start_utc, end_utc FROM availability_windows"
        " WHERE user_id = ? AND start_utc <= ? AND end_utc >= ?",
        (g.user["id"], end_text, start_text),
    ).fetchall()
    start_text = min([start_text, *(row["start_utc"] for row in touching)])
    end_text = max([end_text, *(row["end_utc"] for row in touching)])
    db.executemany("DELETE FROM availability_windows WHERE id = ?", [(r["id"],) for r in touching])
    cursor = db.execute(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (g.user["id"], start_text, end_text),
    )
    return cursor.lastrowid


def _window_json(db, window_id) -> dict:
    row = db.execute(
        "SELECT id, start_utc, end_utc FROM availability_windows WHERE id = ?", (window_id,)
    ).fetchone()
    return {
        "id": row["id"],
        "start": to_local_text(row["start_utc"]),
        "end": to_local_text(row["end_utc"]),
    }


def _transaction(db, work):
    """Run ``work`` holding the write lock, so concurrent edits cannot interleave."""
    db.execute("BEGIN IMMEDIATE")
    try:
        result = work()
    except BaseException:
        db.rollback()
        raise
    db.commit()
    return result


@bp.errorhandler(Refused)
def _refused(error):
    return jsonify(error=error.message), error.status


@bp.before_request
def _only_interviewers():
    if g.user is None or g.user["role"] != "interviewer":
        abort(403)


@bp.get("")
def list_windows():
    start = request.args.get("start", "")
    end = request.args.get("end", "")
    first = parse_wall_clock(start)
    last = parse_wall_clock(end)
    rows = (
        get_db()
        .execute(
            "SELECT id, start_utc, end_utc FROM availability_windows"
            " WHERE user_id = ? AND start_utc < ? AND end_utc > ? ORDER BY start_utc",
            (g.user["id"], to_utc_text(last), to_utc_text(first)),
        )
        .fetchall()
    )
    return jsonify(
        [
            {
                "id": row["id"],
                "start": to_local_text(row["start_utc"]),
                "end": to_local_text(row["end_utc"]),
                "locked": _started(row["start_utc"]),
            }
            for row in rows
        ]
    )


@bp.post("")
def create_window():
    start, end = _body()
    db = get_db()
    window_id = _transaction(db, lambda: _store_merged(db, to_utc_text(start), to_utc_text(end)))
    return jsonify(_window_json(db, window_id)), 201


@bp.put("/<int:window_id>")
def update_window(window_id):
    start, end = _body()
    db = get_db()

    def work():
        current = _own_window(db, window_id)
        if _started(current["start_utc"]):
            raise Refused(_("A window that has already started cannot be changed."))
        db.execute("DELETE FROM availability_windows WHERE id = ?", (window_id,))
        return _store_merged(db, to_utc_text(start), to_utc_text(end))

    return jsonify(_window_json(db, _transaction(db, work)))


@bp.delete("/<int:window_id>")
def delete_window(window_id):
    db = get_db()

    def work():
        current = _own_window(db, window_id)
        if _started(current["start_utc"]):
            raise Refused(_("A window that has already started cannot be changed."))
        db.execute("DELETE FROM availability_windows WHERE id = ?", (window_id,))

    _transaction(db, work)
    return "", 204


def calendar_context() -> dict:
    """Values the calendar page needs: the editable range and the current wall-clock time."""
    first, after_last = range_bounds()
    now_local = clock.now().astimezone(zone()).replace(tzinfo=None, microsecond=0)
    return {
        "range_start": first.isoformat(),
        "range_end": after_last.isoformat(),
        "now_local": now_local.strftime(_LOCAL_FORMAT),
    }
