"""SP-015: status and candidate fields on interviews.

Clock fixed at 2026-12-10 12:00 in Warsaw (11:00 UTC). Ann (interviewer, Java development /
Senior) is available on 2026-12-14 from 09:00Z to 13:00Z.
"""

import sqlite3
from datetime import UTC, datetime

import pytest

from app import candidates
from app.db import init_db
from app.slots import find_slots

NOW = datetime(2026, 12, 10, 11, 0, tzinfo=UTC)
SENIOR = 1
SLOT = ("2026-12-14T10:00:00Z", "2026-12-14T11:00:00Z")


@pytest.fixture(autouse=True)
def fixed_clock(app):
    app.config["NOW"] = lambda: NOW


@pytest.fixture
def java(sql):
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Java development', 'Programowanie w Javie')")
    return sql("SELECT id FROM areas")[0][0]


@pytest.fixture
def ann(sql, make_user, java):
    user_id = make_user("Ann", "interviewer")
    sql(
        "INSERT INTO interviewer_qualifications (user_id, area_id, seniority_id) VALUES (?, ?, ?)",
        (user_id, java, SENIOR),
    )
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (user_id, "2026-12-14T09:00:00Z", "2026-12-14T13:00:00Z"),
    )
    return user_id


@pytest.fixture
def hanna(make_user):
    return make_user("Hanna", "hr")


@pytest.fixture
def record(sql, java, ann, hanna):
    """Insert an interview record; the defaults give a valid ``planned`` one."""

    def _record(status="planned", slot=SLOT, name="Jan Kowalski", **override):
        row = {
            "candidate_name": name,
            "area_id": java,
            "seniority_id": SENIOR,
            "status": status,
            "created_by_id": hanna,
            "created_at": "2026-12-01T08:00:00Z",
            "interviewer_id": ann if slot else None,
            "booked_by_id": hanna if slot else None,
            "start_utc": slot[0] if slot else None,
            "end_utc": slot[1] if slot else None,
        }
        row.update(override)
        sql(
            f"INSERT INTO interviews ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
            tuple(row.values()),
        )
        return sql("SELECT MAX(id) FROM interviews")[0][0]

    return _record


# --- the table ----------------------------------------------------------------------------------


def test_table_has_the_candidate_status_and_slot_columns(sql):
    columns = {row[1]: row for row in sql("PRAGMA table_info(interviews)")}
    assert set(columns) == {
        "id",
        "candidate_name",
        "area_id",
        "seniority_id",
        "status",
        "created_by_id",
        "created_at",
        "interviewer_id",
        "booked_by_id",
        "start_utc",
        "end_utc",
    }
    not_null = {name for name, row in columns.items() if row[3]}
    assert {
        "candidate_name",
        "area_id",
        "seniority_id",
        "status",
        "created_by_id",
        "created_at",
    } <= (not_null)
    assert not {"interviewer_id", "booked_by_id", "start_utc", "end_utc"} & not_null


def test_every_reference_keeps_the_default_no_action(sql):
    refs = {(row[2], row[3]): row[6] for row in sql("PRAGMA foreign_key_list(interviews)")}
    assert refs == {
        ("areas", "area_id"): "NO ACTION",
        ("seniority_levels", "seniority_id"): "NO ACTION",
        ("users", "created_by_id"): "NO ACTION",
        ("users", "interviewer_id"): "NO ACTION",
        ("users", "booked_by_id"): "NO ACTION",
    }


def test_statuses_are_defined_once_and_match_the_database(sql):
    assert candidates.STATUSES == ("new", "planned", "done", "cancelled")
    (ddl,) = sql("SELECT sql FROM sqlite_master WHERE name = 'interviews'")[0]
    for status in candidates.STATUSES:
        assert f"'{status}'" in ddl
    assert candidates.SCHEDULED_STATUSES == ("planned", "done")


@pytest.mark.parametrize(
    ("status", "slot"),
    [("new", None), ("planned", SLOT), ("done", SLOT), ("cancelled", SLOT), ("cancelled", None)],
)
def test_valid_records_are_accepted(record, sql, status, slot):
    record(status, slot)
    assert sql("SELECT status FROM interviews") == [(status,)]


def test_unknown_status_is_refused(record):
    with pytest.raises(sqlite3.IntegrityError):
        record("waiting", None)


def test_a_new_record_cannot_have_a_slot(record):
    with pytest.raises(sqlite3.IntegrityError):
        record("new", SLOT)


@pytest.mark.parametrize("status", ["planned", "done"])
def test_planned_and_done_records_need_a_slot(record, status):
    with pytest.raises(sqlite3.IntegrityError):
        record(status, None)


@pytest.mark.parametrize("missing", ["interviewer_id", "booked_by_id", "start_utc", "end_utc"])
@pytest.mark.parametrize("status", ["planned", "cancelled"])
def test_a_partial_slot_is_refused(record, status, missing):
    with pytest.raises(sqlite3.IntegrityError):
        record(status, SLOT, **{missing: None})


@pytest.mark.parametrize(
    "bounds",
    [("2026-12-14T11:00:00Z", "2026-12-14T10:00:00Z"), ("2026-12-14T10:00:00Z",) * 2],
)
def test_a_slot_must_end_after_it_starts(record, bounds):
    with pytest.raises(sqlite3.IntegrityError):
        record("planned", bounds)


def test_a_record_needs_its_candidate_fields(record):
    for column in ("candidate_name", "area_id", "seniority_id", "created_by_id", "created_at"):
        with pytest.raises(sqlite3.IntegrityError):
            record("new", None, **{column: None})


def test_records_still_block_deleting_what_they_refer_to(record, sql, ann, hanna, java):
    record("planned", SLOT)
    for table, row_id in [("users", ann), ("users", hanna), ("areas", java)]:
        with pytest.raises(sqlite3.IntegrityError):
            sql(f"DELETE FROM {table} WHERE id = ?", (row_id,))
    with pytest.raises(sqlite3.IntegrityError):
        sql("DELETE FROM seniority_levels WHERE id = ?", (SENIOR,))


def test_the_creator_of_an_unplanned_record_cannot_be_deleted_either(record, sql, hanna):
    record("new", None)
    with pytest.raises(sqlite3.IntegrityError):
        sql("DELETE FROM users WHERE id = ?", (hanna,))


# --- the one-time drop of the old table ---------------------------------------------------------


OLD_TABLE = """
CREATE TABLE interviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_name TEXT NOT NULL,
    interviewer_id INTEGER NOT NULL REFERENCES users(id),
    booked_by_id INTEGER NOT NULL REFERENCES users(id),
    area_id INTEGER NOT NULL REFERENCES areas(id),
    seniority_id INTEGER NOT NULL REFERENCES seniority_levels(id),
    start_utc TEXT NOT NULL,
    end_utc TEXT NOT NULL,
    CHECK (end_utc > start_utc)
)
"""


def test_an_old_interviews_table_is_replaced_and_nothing_else_is_touched(
    app, sql, ann, hanna, java
):
    sql("DROP TABLE interviews")
    sql(OLD_TABLE)
    sql(
        "INSERT INTO interviews (candidate_name, interviewer_id, booked_by_id, area_id,"
        " seniority_id, start_utc, end_utc) VALUES ('Old', ?, ?, ?, 1, ?, ?)",
        (ann, hanna, java, *SLOT),
    )
    users_before = sql("SELECT id, name, role FROM users ORDER BY id")
    with app.app_context():
        init_db()
    assert "status" in {row[1] for row in sql("PRAGMA table_info(interviews)")}
    assert sql("SELECT COUNT(*) FROM interviews") == [(0,)]  # the old rows are gone on purpose
    assert sql("SELECT id, name, role FROM users ORDER BY id") == users_before
    assert sql("SELECT COUNT(*) FROM availability_windows") == [(1,)]
    assert sql("SELECT COUNT(*) FROM areas") == [(1,)]
    assert sql("SELECT COUNT(*) FROM interviewer_qualifications") == [(1,)]
    assert sql("SELECT COUNT(*) FROM seniority_levels") == [(3,)]


def test_starting_again_does_not_drop_the_new_table(app, record, sql):
    record("planned", SLOT)
    with app.app_context():
        init_db()
        init_db()
    assert sql("SELECT status FROM interviews") == [("planned",)]


# --- only planned and done records take up time -------------------------------------------------


@pytest.fixture
def ignored(record):
    """Records that must have no effect on anything: unplanned and cancelled ones."""
    record("new", None, name="Nobody")
    record("cancelled", SLOT, name="Gone")
    record("cancelled", None, name="Never")


def free_starts(app, java):
    with app.app_context():
        from app.db import get_db

        return [
            slot.start.strftime("%H:%M")
            for slot in find_slots(get_db(), java, SENIOR, 60)
            if slot.start.day == 14
        ]


def test_the_slot_search_ignores_new_and_cancelled_records(app, java, ann, ignored):
    assert "10:00" in free_starts(app, java)


@pytest.mark.parametrize("status", ["planned", "done"])
def test_the_slot_search_respects_planned_and_done_records(app, java, ann, record, status):
    record(status, SLOT)
    starts = free_starts(app, java)
    assert "10:00" not in starts and "09:30" not in starts and "11:00" in starts


def test_the_interviewer_calendar_lists_only_planned_and_done_records(client, sign_in, ann, record):
    sign_in("interviewer")
    client.post("/logout")
    client.post("/login", data={"user_id": ann})
    record("new", None, name="Nobody")
    record("cancelled", SLOT, name="Gone")
    record("planned", SLOT, name="Planned")
    record("done", ("2026-12-14T12:00:00Z", "2026-12-14T13:00:00Z"), name="Done")
    found = client.get(
        "/interviewer/availability/interviews",
        query_string={"start": "2026-12-10T00:00:00", "end": "2026-12-25T00:00:00"},
    ).get_json()
    assert [item["candidate"] for item in found] == ["Planned", "Done"]


def test_window_protection_ignores_new_and_cancelled_records(client, sql, ann, ignored):
    client.post("/login", data={"user_id": ann})
    (window_id,) = sql("SELECT id FROM availability_windows")[0]
    # The cancelled record lies inside the window; it must not keep the window from being deleted.
    assert client.delete(f"/interviewer/availability/{window_id}").status_code == 204


def test_window_protection_still_counts_done_records(client, sql, ann, record):
    client.post("/login", data={"user_id": ann})
    record("done", SLOT)
    (window_id,) = sql("SELECT id FROM availability_windows")[0]
    assert client.delete(f"/interviewer/availability/{window_id}").status_code == 400


@pytest.mark.parametrize("role", ["hr", "admin"])
def test_the_scheduled_interviews_page_lists_only_planned_and_done_records(
    client, sign_in, role, record
):
    record("new", None, name="Nobody")
    record("cancelled", SLOT, name="Gone")
    record("planned", SLOT, name="Planned")
    record("done", ("2026-12-14T12:00:00Z", "2026-12-14T13:00:00Z"), name="Done")
    sign_in(role)
    body = client.get("/interviews").get_data(as_text=True)
    assert "Planned" in body and "Done" in body
    assert "Nobody" not in body and "Gone" not in body
