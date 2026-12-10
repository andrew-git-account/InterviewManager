"""SP-004: availability windows (JSON endpoints and the calendar page).

The clock is fixed at 2026-12-10 12:00 in Warsaw (11:00 UTC, winter time), so the editable range
is 2026-12-10 to 2026-12-23. Wall-clock strings are Warsaw time; the database holds UTC.
"""

from datetime import UTC, datetime

import pytest

URL = "/interviewer/availability"
NOW = datetime(2026, 12, 10, 11, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fixed_clock(app):
    app.config["NOW"] = lambda: NOW


@pytest.fixture
def interviewer(sign_in):
    return sign_in("interviewer")


def window(day, start, end):
    """Wall-clock start and end for a window on ``day``, e.g. ("2026-12-14", "10:00", "12:00")."""
    return {"start": f"{day}T{start}:00", "end": f"{day}T{end}:00"}


def create(client, day="2026-12-14", start="10:00", end="12:00"):
    return client.post(URL, json=window(day, start, end))


def stored(sql, user_id=None):
    query = "SELECT start_utc, end_utc FROM availability_windows"
    if user_id is None:
        return sql(query + " ORDER BY start_utc")
    return sql(query + " WHERE user_id = ? ORDER BY start_utc", (user_id,))


def listing(client, start="2026-12-10T00:00:00", end="2026-12-25T00:00:00"):
    return client.get(URL, query_string={"start": start, "end": end})


def login(app, user_id):
    client = app.test_client()
    assert client.post("/login", data={"user_id": user_id}).status_code == 302
    return client


# --- creating ------------------------------------------------------------------------------


def test_create_stores_utc_and_answers_with_wall_clock(client, interviewer, sql):
    response = create(client)
    assert response.status_code == 201
    body = response.get_json()
    assert body["start"] == "2026-12-14T10:00:00" and body["end"] == "2026-12-14T12:00:00"
    assert stored(sql) == [("2026-12-14T09:00:00Z", "2026-12-14T11:00:00Z")]
    assert sql("SELECT user_id FROM availability_windows") == [(interviewer,)]


def test_created_window_is_listed_in_wall_clock(client, interviewer):
    created = create(client).get_json()
    assert listing(client).get_json() == [
        {
            "id": created["id"],
            "start": "2026-12-14T10:00:00",
            "end": "2026-12-14T12:00:00",
            "locked": False,
        }
    ]


@pytest.mark.parametrize(
    ("day", "start", "end"),
    [
        ("2026-12-14", "10:00", "11:00"),  # exactly one hour
        ("2026-12-14", "10:30", "12:00"),  # half-hour steps
        ("2026-12-14", "00:00", "01:00"),  # any time of day
        ("2026-12-14", "23:00", "24:00"),  # ends at midnight
        ("2026-12-10", "12:00", "13:00"),  # starts exactly now
        ("2026-12-23", "10:00", "12:00"),  # last day of the range
    ],
)
def test_accepted_windows(client, interviewer, day, start, end):
    body = window(day, start, end)
    if end == "24:00":
        body["end"] = "2026-12-15T00:00:00"
    assert client.post(URL, json=body).status_code == 201


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        ("2026-12-14T10:15:00", "2026-12-14T12:00:00", "Times must be on the hour or half hour."),
        ("2026-12-14T10:00:00", "2026-12-14T12:15:00", "Times must be on the hour or half hour."),
        ("2026-12-14T10:00:30", "2026-12-14T12:00:00", "Times must be on the hour or half hour."),
        ("2026-12-14T12:00:00", "2026-12-14T10:00:00", "The window must end after it starts."),
        ("2026-12-14T10:00:00", "2026-12-14T10:00:00", "The window must end after it starts."),
        ("2026-12-14T10:00:00", "2026-12-14T10:30:00", "A window must be at least 1 hour long."),
        ("2026-12-14T22:00:00", "2026-12-15T01:00:00", "A window must stay within one day."),
        ("2026-12-14T10:00:00", "2026-12-16T10:00:00", "A window must stay within one day."),
        ("2026-12-10T10:00:00", "2026-12-10T14:00:00", "A window cannot start in the past."),
        ("2026-12-09T10:00:00", "2026-12-09T14:00:00", "A window cannot start in the past."),
        (
            "2026-12-24T10:00:00",
            "2026-12-24T12:00:00",
            "A window must be within the next two weeks.",
        ),
        (
            "2027-01-14T10:00:00",
            "2027-01-14T12:00:00",
            "A window must be within the next two weeks.",
        ),
    ],
)
def test_refused_windows_are_not_stored(client, interviewer, sql, start, end, message):
    client.set_cookie("lang", "en")
    response = client.post(URL, json={"start": start, "end": end})
    assert response.status_code == 400
    assert response.get_json() == {"error": message}
    assert stored(sql) == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"start": "2026-12-14T10:00:00"},
        {"start": "nope", "end": "2026-12-14T12:00:00"},
        {"start": 5, "end": 6},
        {
            "start": "2026-12-14T10:00:00Z",
            "end": "2026-12-14T12:00:00Z",
        },  # offsets are not accepted
        {"start": "2026-12-14T10:00:00+01:00", "end": "2026-12-14T12:00:00+01:00"},
        [],
        "text",
    ],
)
def test_unreadable_times_are_refused(client, interviewer, sql, body):
    client.set_cookie("lang", "en")
    response = client.post(URL, json=body)
    assert response.status_code == 400
    assert response.get_json() == {"error": "The calendar sent a time that could not be read."}
    assert stored(sql) == []


def test_requests_must_be_json(client, interviewer, sql):
    response = client.post(URL, data=window("2026-12-14", "10:00", "12:00"))
    assert response.status_code == 415
    response = client.post(URL, data='{"start": 1}', content_type="text/plain")
    assert response.status_code == 415
    assert stored(sql) == []


# --- merging -------------------------------------------------------------------------------


def test_overlapping_windows_are_merged(client, interviewer, sql):
    create(client, start="10:00", end="12:00")
    response = create(client, start="11:00", end="14:00")
    assert response.get_json()["start"] == "2026-12-14T10:00:00"
    assert response.get_json()["end"] == "2026-12-14T14:00:00"
    assert stored(sql) == [("2026-12-14T09:00:00Z", "2026-12-14T13:00:00Z")]


def test_touching_windows_are_merged_on_both_sides(client, interviewer, sql):
    create(client, start="10:00", end="12:00")
    create(client, start="12:00", end="14:00")
    create(client, start="08:00", end="10:00")
    assert stored(sql) == [("2026-12-14T07:00:00Z", "2026-12-14T13:00:00Z")]


def test_a_window_bridging_two_others_joins_all_three(client, interviewer, sql):
    create(client, start="08:00", end="10:00")
    create(client, start="14:00", end="16:00")
    create(client, start="09:00", end="15:00")
    assert stored(sql) == [("2026-12-14T07:00:00Z", "2026-12-14T15:00:00Z")]


def test_a_window_inside_another_changes_nothing(client, interviewer, sql):
    create(client, start="08:00", end="16:00")
    create(client, start="10:00", end="12:00")
    assert stored(sql) == [("2026-12-14T07:00:00Z", "2026-12-14T15:00:00Z")]


def test_windows_with_a_gap_stay_separate(client, interviewer, sql):
    create(client, start="08:00", end="10:00")
    create(client, start="10:30", end="12:00")
    assert len(stored(sql)) == 2


def test_windows_of_different_interviewers_are_never_merged(
    app, client, interviewer, sql, make_user
):
    other = make_user("Other", "interviewer")
    create(client, start="10:00", end="12:00")
    create(login(app, other), start="11:00", end="13:00")
    assert len(stored(sql)) == 2
    assert stored(sql, interviewer) == [("2026-12-14T09:00:00Z", "2026-12-14T11:00:00Z")]
    assert stored(sql, other) == [("2026-12-14T10:00:00Z", "2026-12-14T12:00:00Z")]


def test_merging_with_a_started_window_keeps_the_earlier_start(client, interviewer, sql):
    # 09:00-13:00 Warsaw today has started (it is 12:00).
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (interviewer, "2026-12-10T08:00:00Z", "2026-12-10T12:00:00Z"),
    )
    response = create(client, day="2026-12-10", start="13:00", end="15:00")
    assert response.status_code == 201
    assert response.get_json()["start"] == "2026-12-10T09:00:00"
    assert stored(sql) == [("2026-12-10T08:00:00Z", "2026-12-10T14:00:00Z")]


# --- updating (move and resize) --------------------------------------------------------------


def put(client, window_id, day="2026-12-15", start="10:00", end="12:00"):
    return client.put(f"{URL}/{window_id}", json=window(day, start, end))


def test_move_to_another_time_and_day(client, interviewer, sql):
    window_id = create(client).get_json()["id"]
    response = put(client, window_id, day="2026-12-16", start="14:00", end="17:00")
    assert response.status_code == 200
    assert stored(sql) == [("2026-12-16T13:00:00Z", "2026-12-16T16:00:00Z")]


def test_resize_keeps_a_single_row(client, interviewer, sql):
    window_id = create(client).get_json()["id"]
    put(client, window_id, day="2026-12-14", start="09:00", end="13:00")
    assert stored(sql) == [("2026-12-14T08:00:00Z", "2026-12-14T12:00:00Z")]


def test_moving_onto_another_window_merges_them(client, interviewer, sql):
    first = create(client, start="08:00", end="10:00").get_json()["id"]
    create(client, start="12:00", end="14:00")
    put(client, first, day="2026-12-14", start="11:00", end="13:00")
    assert stored(sql) == [("2026-12-14T10:00:00Z", "2026-12-14T13:00:00Z")]


@pytest.mark.parametrize(
    ("day", "start", "end"),
    [
        ("2026-12-15", "10:15", "12:00"),
        ("2026-12-15", "10:00", "10:30"),
        ("2026-12-15", "22:00", "25:00"),
        ("2026-12-09", "10:00", "12:00"),
        ("2026-12-24", "10:00", "12:00"),
    ],
)
def test_refused_update_changes_nothing(client, interviewer, sql, day, start, end):
    window_id = create(client).get_json()["id"]
    body = window(day, start, end)
    if end == "25:00":
        body["end"] = "2026-12-16T01:00:00"
    assert client.put(f"{URL}/{window_id}", json=body).status_code == 400
    assert stored(sql) == [("2026-12-14T09:00:00Z", "2026-12-14T11:00:00Z")]


def test_started_window_cannot_be_moved_or_resized(client, interviewer, sql):
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (interviewer, "2026-12-10T08:00:00Z", "2026-12-10T14:00:00Z"),
    )
    window_id = sql("SELECT id FROM availability_windows")[0][0]
    client.set_cookie("lang", "en")
    response = put(client, window_id, day="2026-12-11", start="10:00", end="12:00")
    assert response.status_code == 400
    assert response.get_json() == {"error": "A window that has already started cannot be changed."}
    assert put(client, window_id, day="2026-12-10", start="13:00", end="18:00").status_code == 400
    assert stored(sql) == [("2026-12-10T08:00:00Z", "2026-12-10T14:00:00Z")]


# --- deleting ------------------------------------------------------------------------------


def test_delete_removes_the_window(client, interviewer, sql):
    window_id = create(client).get_json()["id"]
    other = create(client, start="15:00", end="17:00").get_json()["id"]
    response = client.delete(f"{URL}/{window_id}")
    assert response.status_code == 204
    assert stored(sql) == [("2026-12-14T14:00:00Z", "2026-12-14T16:00:00Z")]
    assert other != window_id


def test_started_window_cannot_be_deleted(client, interviewer, sql):
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (interviewer, "2026-12-10T08:00:00Z", "2026-12-10T14:00:00Z"),
    )
    window_id = sql("SELECT id FROM availability_windows")[0][0]
    assert client.delete(f"{URL}/{window_id}").status_code == 400
    assert len(stored(sql)) == 1


# --- whose windows -------------------------------------------------------------------------


def test_other_interviewers_windows_give_404_and_stay_untouched(
    app, client, interviewer, sql, make_user
):
    other = make_user("Other", "interviewer")
    theirs = create(login(app, other)).get_json()["id"]
    assert put(client, theirs).status_code == 404
    assert client.delete(f"{URL}/{theirs}").status_code == 404
    assert stored(sql, other) == [("2026-12-14T09:00:00Z", "2026-12-14T11:00:00Z")]
    assert listing(client).get_json() == []


def test_unknown_window_gives_404(client, interviewer):
    assert put(client, 999).status_code == 404
    assert client.delete(f"{URL}/999").status_code == 404


@pytest.mark.parametrize("role", ["hr", "admin"])
def test_other_roles_get_403(client, sign_in, sql, make_user, role):
    owner = make_user("Owner", "interviewer")
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (owner, "2026-12-14T09:00:00Z", "2026-12-14T11:00:00Z"),
    )
    sign_in(role)
    assert listing(client).status_code == 403
    assert create(client).status_code == 403
    assert put(client, 1).status_code == 403
    assert client.delete(f"{URL}/1").status_code == 403
    assert len(stored(sql)) == 1


def test_signed_out_visitors_are_sent_to_login(client, sql):
    for response in (listing(client), create(client), put(client, 1), client.delete(f"{URL}/1")):
        assert response.status_code == 302
        assert response.headers["Location"] == "/login"
    assert stored(sql) == []


# --- listing -------------------------------------------------------------------------------


def test_listing_returns_windows_overlapping_the_range_only(client, interviewer):
    create(client, day="2026-12-14", start="10:00", end="12:00")
    create(client, day="2026-12-20", start="10:00", end="12:00")
    found = listing(client, "2026-12-14T00:00:00", "2026-12-15T00:00:00").get_json()
    assert [w["start"] for w in found] == ["2026-12-14T10:00:00"]
    # a window that merely ends at the range start is not part of it
    assert listing(client, "2026-12-14T12:00:00", "2026-12-15T00:00:00").get_json() == []
    assert len(listing(client).get_json()) == 2


def test_listing_marks_started_windows_as_locked(client, interviewer, sql):
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (interviewer, "2026-12-10T08:00:00Z", "2026-12-10T14:00:00Z"),
    )
    create(client)
    assert [w["locked"] for w in listing(client).get_json()] == [True, False]


@pytest.mark.parametrize(
    "params", [{}, {"start": "x", "end": "y"}, {"start": "2026-12-10T00:00:00"}]
)
def test_listing_with_bad_parameters_is_refused(client, interviewer, params):
    assert client.get(URL, query_string=params).status_code == 400


# --- time zone and daylight saving -----------------------------------------------------------


def test_spring_day_is_23_hours_long_and_skipped_times_are_refused(app, client, interviewer, sql):
    app.config["NOW"] = lambda: datetime(2027, 3, 26, 8, 0, tzinfo=UTC)
    body = {"start": "2027-03-28T00:00:00", "end": "2027-03-29T00:00:00"}
    assert client.post(URL, json=body).status_code == 201
    assert stored(sql) == [("2027-03-27T23:00:00Z", "2027-03-28T22:00:00Z")]  # 23 hours
    assert listing(client, "2027-03-28T00:00:00", "2027-03-29T00:00:00").get_json()[0]["end"] == (
        "2027-03-29T00:00:00"
    )
    sql("DELETE FROM availability_windows")
    client.set_cookie("lang", "en")
    skipped = client.post(URL, json={"start": "2027-03-28T02:30:00", "end": "2027-03-28T05:00:00"})
    assert skipped.status_code == 400
    assert skipped.get_json() == {"error": "That time does not exist on the day the clocks change."}
    assert (
        client.post(
            URL, json={"start": "2027-03-28T01:00:00", "end": "2027-03-28T04:00:00"}
        ).status_code
        == 201
    )
    assert stored(sql) == [("2027-03-28T00:00:00Z", "2027-03-28T02:00:00Z")]


def test_length_is_real_elapsed_time_across_the_clock_change(app, client, interviewer, sql):
    app.config["NOW"] = lambda: datetime(2027, 3, 26, 8, 0, tzinfo=UTC)
    # 01:30 to 03:00 looks like 90 minutes on the wall clock but is only 30 minutes long.
    response = client.post(URL, json={"start": "2027-03-28T01:30:00", "end": "2027-03-28T03:00:00"})
    assert response.status_code == 400
    assert stored(sql) == []


def test_autumn_day_is_25_hours_long(app, client, interviewer, sql):
    app.config["NOW"] = lambda: datetime(2027, 10, 29, 8, 0, tzinfo=UTC)
    body = {"start": "2027-10-31T00:00:00", "end": "2027-11-01T00:00:00"}
    assert client.post(URL, json=body).status_code == 201
    assert stored(sql) == [("2027-10-30T22:00:00Z", "2027-10-31T23:00:00Z")]  # 25 hours


def test_range_and_day_follow_the_configured_zone(app, client, interviewer):
    # 23:30 UTC on the 10th is already the 11th in Warsaw: the 10th is no longer in the range.
    app.config["NOW"] = lambda: datetime(2026, 12, 10, 23, 30, tzinfo=UTC)
    assert create(client, day="2026-12-10", start="22:00", end="24:00").status_code == 400
    assert create(client, day="2026-12-11", start="10:00", end="12:00").status_code == 201
    app.config["TIMEZONE"] = "UTC"
    assert create(client, day="2026-12-10", start="23:30", end="24:00").status_code == 400  # short
    assert listing(client, "2026-12-10T00:00:00", "2026-12-25T00:00:00").status_code == 200


def test_default_clock_is_the_real_utc_time(app):
    from app import clock

    del app.config["NOW"]
    with app.app_context():
        assert abs((clock.now() - datetime.now(UTC)).total_seconds()) < 5
        assert clock.now().tzinfo is not None


# --- rules from SP-003 apply to users with windows -----------------------------------------


def test_user_with_windows_cannot_be_deleted_or_change_role(app, client, interviewer, sql):
    create(client)
    admin = login(app, sql("SELECT id FROM users WHERE role = 'admin'")[0][0])
    admin.post(f"/admin/users/{interviewer}/delete")
    assert sql("SELECT COUNT(*) FROM users WHERE id = ?", (interviewer,)) == [(1,)]
    response = admin.post(f"/admin/users/{interviewer}/edit", data={"name": "Test", "role": "hr"})
    assert response.status_code == 400
    assert sql("SELECT role FROM users WHERE id = ?", (interviewer,)) == [("interviewer",)]
    # once the windows are gone the user can be deleted again
    sql("DELETE FROM availability_windows")
    admin.post(f"/admin/users/{interviewer}/delete")
    assert sql("SELECT COUNT(*) FROM users WHERE id = ?", (interviewer,)) == [(0,)]


# --- messages in both languages ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("lang", "message"),
    [
        ("en", "A window must be at least 1 hour long."),
        ("pl", "Okno musi trwać co najmniej 1 godzinę."),
    ],
)
def test_error_messages_follow_the_language(client, interviewer, lang, message):
    client.set_cookie("lang", lang)
    response = create(client, start="10:00", end="10:30")
    assert response.get_json() == {"error": message}


# --- the page ----------------------------------------------------------------------------------


def test_calendar_page_carries_range_and_clock_and_loads_local_scripts(client, interviewer):
    html = client.get("/interviewer").get_data(as_text=True)
    assert 'id="calendar"' in html
    assert 'data-range-start="2026-12-10"' in html
    assert 'data-range-end="2026-12-24"' in html  # the day after the 14th day
    assert 'data-now="2026-12-10T12:00:00"' in html
    assert 'data-locale="pl"' in html
    assert 'src="/static/vendor/fullcalendar/index.global.min.js"' in html
    assert 'src="/static/availability.js"' in html
    assert "http://" not in html.split("<body")[1] and "https://" not in html.split("<body")[1]


@pytest.mark.parametrize(
    ("lang", "heading", "label"),
    [("en", "My availability", "Available"), ("pl", "Moja dostępność", "Dostępny")],
)
def test_calendar_page_text_follows_the_language(client, interviewer, lang, heading, label):
    client.set_cookie("lang", lang)
    html = client.get("/interviewer").get_data(as_text=True)
    assert heading in html
    assert f'data-label="{label}"' in html
    assert f'data-locale="{lang}"' in html


def test_vendored_scripts_are_served_without_signing_in(client):
    for name in ("index.global.min.js", "pl.global.min.js", "LICENSE.md"):
        assert client.get(f"/static/vendor/fullcalendar/{name}").status_code == 200
    assert client.get("/static/availability.js").status_code == 200
