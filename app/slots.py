"""Free interview slots for the HR search (SP-005).

A slot is a start time on the 30-minute clock grid (:00 or :30 in the configured zone) such that
the whole interview fits inside one availability window of an interviewer who holds the exact
(area, seniority) qualification. Times taken by a booked interview of the same interviewer
(SP-011) are left out.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta

from flask_babel import gettext as _

from . import clock
from .availability import (
    STEP_MINUTES,
    from_utc_text,
    range_bounds,
    to_utc_text,
    zone,
)

MAX_NAME_LENGTH = 100
DURATIONS = (30, 60, 90, 120)
DEFAULT_DURATION = 60
STEP = timedelta(minutes=STEP_MINUTES)


@dataclass(frozen=True)
class Slot:
    start: datetime  # aware, UTC
    end: datetime  # aware, UTC
    interviewer_id: int
    interviewer_name: str


def duration_options():
    """(minutes, label) pairs for the duration select, in the active language."""
    labels = {
        30: _("30 minutes"),
        60: _("1 hour"),
        90: _("1 hour 30 minutes"),
        120: _("2 hours"),
    }
    return [(minutes, labels[minutes]) for minutes in DURATIONS]


def _round_up_to_grid(instant: datetime) -> datetime:
    """The first instant at or after ``instant`` that is :00 or :30 on the local wall clock."""
    naive = instant.astimezone(zone()).replace(tzinfo=None)
    whole = naive.replace(second=0, microsecond=0)
    if naive != whole or naive.minute % STEP_MINUTES:
        naive = whole + timedelta(minutes=STEP_MINUTES - naive.minute % STEP_MINUTES)
    # A wall-clock time skipped by a clock change resolves to the instant just after the gap.
    return naive.replace(tzinfo=zone()).astimezone(UTC)


def find_slots(db, area_id: int, seniority_id: int, minutes: int) -> list[Slot]:
    """All free slots for the pair and duration, ordered by start time, then interviewer name."""
    now = clock.now()
    _first_day, after_last = range_bounds()
    limit = datetime.combine(after_last, time.min, tzinfo=zone()).astimezone(UTC)
    length = timedelta(minutes=minutes)
    rows = db.execute(
        "SELECT u.id, u.name, w.start_utc, w.end_utc"
        " FROM interviewer_qualifications q"
        " JOIN users u ON u.id = q.user_id AND u.role = 'interviewer'"
        " JOIN availability_windows w ON w.user_id = u.id"
        " WHERE q.area_id = ? AND q.seniority_id = ? AND w.end_utc > ?",
        (area_id, seniority_id, to_utc_text(now)),
    ).fetchall()
    booked = {}
    for row in db.execute(
        "SELECT interviewer_id, start_utc, end_utc FROM interviews WHERE end_utc > ?",
        (to_utc_text(now),),
    ):
        booked.setdefault(row["interviewer_id"], []).append(
            (from_utc_text(row["start_utc"]), from_utc_text(row["end_utc"]))
        )
    slots = []
    for row in rows:
        taken = booked.get(row["id"], [])
        window_end = from_utc_text(row["end_utc"])
        start = _round_up_to_grid(max(from_utc_text(row["start_utc"]), now))
        while start < limit and start + length <= window_end:
            # An interview that ends exactly when the slot starts (or starts when it ends)
            # does not block it.
            if not any(begin < start + length and finish > start for begin, finish in taken):
                slots.append(Slot(start, start + length, row["id"], row["name"]))
            start += STEP
    slots.sort(key=lambda slot: (slot.start, slot.interviewer_name.casefold(), slot.interviewer_id))
    return slots


def _exists(db, table: str, raw) -> bool:
    try:
        item_id = int(raw)
    except (TypeError, ValueError):
        return False
    return db.execute(f"SELECT 1 FROM {table} WHERE id = ?", (item_id,)).fetchone() is not None


def parse_search(db, args) -> tuple[dict, dict]:
    """Read the search form from the query string: (values to show again, errors by field)."""
    values = {
        "name": (args.get("name") or "").strip(),
        "area": args.get("area", ""),
        "seniority": args.get("seniority", ""),
        "duration": args.get("duration", str(DEFAULT_DURATION)),
    }
    errors = {}
    if not values["name"]:
        errors["name"] = _("Name is required.")
    elif len(values["name"]) > MAX_NAME_LENGTH:
        errors["name"] = _("Name must be at most %(max)d characters.", max=MAX_NAME_LENGTH)
    if not _exists(db, "areas", values["area"]):
        errors["area"] = _("Select an area.")
    if not _exists(db, "seniority_levels", values["seniority"]):
        errors["seniority"] = _("Select a seniority level.")
    if values["duration"] not in {str(minutes) for minutes in DURATIONS}:
        errors["duration"] = _("Select a duration.")
    return values, errors
