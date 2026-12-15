"""SP-012: booked interviews on the interviewer calendar and protection of booked windows.

The clock is fixed at 2026-12-10 12:00 in Warsaw (11:00 UTC). Ann's window on 2026-12-14 is
10:00-14:00 Warsaw time (09:00Z-13:00Z) and her interview inside it is 11:00-12:00 (10:00Z-11:00Z).
"""

from datetime import UTC, datetime

import pytest

URL = "/interviewer/availability"
NOW = datetime(2026, 12, 10, 11, 0, tzinfo=UTC)
SENIOR, REGULAR, JUNIOR = 1, 2, 3
DAY = "2026-12-14"
REFUSED_EN = (
    "This change would leave the interview with Jan Kowalski "
    "(Dec 14, 2026, 11:00 AM – 12:00 PM) outside your availability."
)


@pytest.fixture(autouse=True)
def fixed_clock(app):
    app.config["NOW"] = lambda: NOW


@pytest.fixture
def ann(sign_in):
    return sign_in("interviewer")


@pytest.fixture
def java(sql):
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Java development', 'Programowanie w Javie')")
    return sql("SELECT id FROM areas")[0][0]


@pytest.fixture
def hr(make_user):
    return make_user("Hanna", "hr")


def add_window(sql, user_id, start_utc, end_utc):
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (user_id, start_utc, end_utc),
    )
    return sql("SELECT MAX(id) FROM availability_windows")[0][0]


def add_interview(
    sql, interviewer, hr, area, start_utc, end_utc, name="Jan Kowalski", level=SENIOR
):
    sql(
        "INSERT INTO interviews (candidate_name, area_id, seniority_id, status, created_by_id,"
        " created_at, interviewer_id, booked_by_id, start_utc, end_utc)"
        " VALUES (?, ?, ?, 'planned', ?, '2026-12-01T08:00:00Z', ?, ?, ?, ?)",
        (name, area, level, hr, interviewer, hr, start_utc, end_utc),
    )


@pytest.fixture
def booked(sql, ann, hr, java):
    """Ann's window 10:00-14:00 with an interview 11:00-12:00 inside it; returns the window id."""
    window = add_window(sql, ann, "2026-12-14T09:00:00Z", "2026-12-14T13:00:00Z")
    add_interview(sql, ann, hr, java, "2026-12-14T10:00:00Z", "2026-12-14T11:00:00Z")
    return window


def windows(sql):
    return sql("SELECT start_utc, end_utc FROM availability_windows ORDER BY start_utc, id")


def put(client, window_id, start, end, day=DAY):
    return client.put(
        f"{URL}/{window_id}", json={"start": f"{day}T{start}:00", "end": f"{day}T{end}:00"}
    )


def listing(client, start="2026-12-10T00:00:00", end="2026-12-25T00:00:00"):
    return client.get(f"{URL}/interviews", query_string={"start": start, "end": end})


# --- listing the interviews ---------------------------------------------------------------------


def test_the_calendar_lists_the_interviewers_own_interviews(client, sql, booked):
    client.set_cookie("lang", "en")
    found = listing(client).get_json()
    assert found == [
        {
            "id": 1,
            "candidate": "Jan Kowalski",
            "area": "Java development",
            "level": "Senior",
            "start": "2026-12-14T11:00:00",
            "end": "2026-12-14T12:00:00",
        }
    ]


def test_area_and_level_follow_the_active_language(client, sql, booked):
    client.set_cookie("lang", "pl")
    found = listing(client).get_json()[0]
    assert (found["area"], found["level"]) == ("Programowanie w Javie", "Starszy")
    assert found["candidate"] == "Jan Kowalski"  # data is never translated


def test_interviews_are_ordered_and_limited_to_the_range(client, sql, booked, ann, hr, java):
    add_interview(sql, ann, hr, java, "2026-12-16T09:00:00Z", "2026-12-16T10:00:00Z", name="Eve")
    add_interview(sql, ann, hr, java, "2026-12-12T09:00:00Z", "2026-12-12T10:00:00Z", name="Dan")
    assert [i["candidate"] for i in listing(client).get_json()] == ["Dan", "Jan Kowalski", "Eve"]
    one_day = listing(client, "2026-12-14T00:00:00", "2026-12-15T00:00:00").get_json()
    assert [i["candidate"] for i in one_day] == ["Jan Kowalski"]
    # an interview that merely ends where the range starts is not part of it
    assert listing(client, "2026-12-14T12:00:00", "2026-12-15T00:00:00").get_json() == []


def test_other_interviewers_interviews_are_not_listed(client, sql, ann, hr, java, make_user):
    bob = make_user("Bob", "interviewer")
    add_interview(sql, bob, hr, java, "2026-12-14T10:00:00Z", "2026-12-14T11:00:00Z", name="Secret")
    assert listing(client).get_json() == []


@pytest.mark.parametrize(
    "params", [{}, {"start": "x", "end": "y"}, {"start": "2026-12-10T00:00:00"}]
)
def test_listing_with_bad_parameters_is_refused(client, ann, params):
    assert client.get(f"{URL}/interviews", query_string=params).status_code == 400


@pytest.mark.parametrize("role", ["hr", "admin"])
def test_other_roles_get_403(client, sign_in, role):
    sign_in(role)
    assert listing(client).status_code == 403


def test_signed_out_visitors_are_sent_to_login(client):
    response = listing(client)
    assert response.status_code == 302 and response.headers["Location"] == "/login"


# --- protecting windows that hold an interview --------------------------------------------------


def test_a_window_with_an_interview_cannot_be_deleted(client, sql, booked):
    client.set_cookie("lang", "en")
    response = client.delete(f"{URL}/{booked}")
    assert response.status_code == 400
    assert response.get_json() == {"error": REFUSED_EN}
    assert windows(sql) == [("2026-12-14T09:00:00Z", "2026-12-14T13:00:00Z")]


def test_shrinking_to_exactly_the_interview_is_allowed(client, sql, booked):
    assert put(client, booked, "11:00", "12:00").status_code == 200
    assert windows(sql) == [("2026-12-14T10:00:00Z", "2026-12-14T11:00:00Z")]


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("11:30", "14:00"),  # cuts off the start of the interview
        ("10:00", "11:30"),  # cuts off the end
        ("12:00", "14:00"),  # leaves it out completely
        ("10:00", "11:00"),
    ],
)
def test_shrinking_into_the_interview_is_refused_and_changes_nothing(
    client, sql, booked, start, end
):
    client.set_cookie("lang", "en")
    response = put(client, booked, start, end)
    assert response.status_code == 400
    assert response.get_json() == {"error": REFUSED_EN}
    assert windows(sql) == [("2026-12-14T09:00:00Z", "2026-12-14T13:00:00Z")]


def test_moving_the_window_away_from_the_interview_is_refused(client, sql, booked):
    assert put(client, booked, "10:00", "14:00", day="2026-12-15").status_code == 400
    assert windows(sql) == [("2026-12-14T09:00:00Z", "2026-12-14T13:00:00Z")]


def test_moving_and_extending_while_still_covering_is_allowed(client, sql, booked):
    slid = put(client, booked, "10:30", "14:30")  # slides, still covers
    assert slid.status_code == 200
    # a move or resize replaces the row, so the answer carries the window's new id
    assert put(client, slid.get_json()["id"], "08:00", "18:00").status_code == 200  # extends
    assert windows(sql) == [("2026-12-14T07:00:00Z", "2026-12-14T17:00:00Z")]


def test_creating_a_window_next_to_the_interview_window_keeps_it_covered(client, sql, booked):
    response = client.post(URL, json={"start": f"{DAY}T14:00:00", "end": f"{DAY}T16:00:00"})
    assert response.status_code == 201  # merged with the existing window
    assert windows(sql) == [("2026-12-14T09:00:00Z", "2026-12-14T15:00:00Z")]


def test_other_windows_and_days_can_be_changed_freely(client, sql, booked, ann):
    other = add_window(sql, ann, "2026-12-16T09:00:00Z", "2026-12-16T11:00:00Z")
    moved = put(client, other, "12:00", "15:00", day="2026-12-16")
    assert moved.status_code == 200
    assert client.delete(f"{URL}/{moved.get_json()['id']}").status_code == 204
    assert windows(sql) == [("2026-12-14T09:00:00Z", "2026-12-14T13:00:00Z")]


def test_one_of_two_windows_covering_the_interview_can_be_deleted(client, sql, booked, ann):
    # The API merges overlapping windows, so a second one is inserted directly.
    second = add_window(sql, ann, "2026-12-14T09:30:00Z", "2026-12-14T12:00:00Z")
    assert client.delete(f"{URL}/{second}").status_code == 204  # the first still covers
    assert client.delete(f"{URL}/{booked}").status_code == 400  # now it is the only cover
    assert windows(sql) == [("2026-12-14T09:00:00Z", "2026-12-14T13:00:00Z")]


def test_an_interview_spanning_two_touching_windows_is_covered_by_both(client, sql, ann, hr, java):
    first = add_window(sql, ann, "2026-12-14T09:00:00Z", "2026-12-14T10:30:00Z")
    second = add_window(sql, ann, "2026-12-14T10:30:00Z", "2026-12-14T13:00:00Z")
    add_interview(sql, ann, hr, java, "2026-12-14T10:00:00Z", "2026-12-14T11:00:00Z")  # 11:00-12:00
    assert client.delete(f"{URL}/{first}").status_code == 400
    assert client.delete(f"{URL}/{second}").status_code == 400
    # an unrelated change leaves the spanning interview covered: the two windows count as one
    elsewhere = add_window(sql, ann, "2026-12-16T09:00:00Z", "2026-12-16T11:00:00Z")
    assert client.delete(f"{URL}/{elsewhere}").status_code == 204
    # the part of a window that holds no interview can still be cut back
    assert put(client, first, "10:30", "11:30").status_code == 200
    assert windows(sql) == [("2026-12-14T09:30:00Z", "2026-12-14T13:00:00Z")]


def test_another_interviewers_interview_never_blocks_changes(client, sql, ann, hr, java, make_user):
    bob = make_user("Bob", "interviewer")
    window = add_window(sql, ann, "2026-12-14T09:00:00Z", "2026-12-14T13:00:00Z")
    add_window(sql, bob, "2026-12-14T09:00:00Z", "2026-12-14T13:00:00Z")
    add_interview(sql, bob, hr, java, "2026-12-14T10:00:00Z", "2026-12-14T11:00:00Z")
    assert client.delete(f"{URL}/{window}").status_code == 204


def test_each_of_several_interviews_is_protected(client, sql, booked, ann, hr, java):
    add_interview(sql, ann, hr, java, "2026-12-14T12:00:00Z", "2026-12-14T13:00:00Z", name="Eve")
    # 10:00Z-11:00Z (Jan) and 12:00Z-13:00Z (Eve): both stay inside 10:00Z-13:00Z
    shrunk = put(client, booked, "11:00", "14:00")
    assert shrunk.status_code == 200
    # cutting the end would leave Eve out
    response = put(client, shrunk.get_json()["id"], "11:00", "13:00")
    assert response.status_code == 400
    assert "Eve" in response.get_json()["error"]


def test_the_refusal_is_translated(client, sql, booked):
    client.set_cookie("lang", "pl")
    response = client.delete(f"{URL}/{booked}")
    assert response.status_code == 400
    assert response.get_json() == {
        "error": "Ta zmiana pozostawiłaby rozmowę z kandydatem Jan Kowalski "
        "(14.12.2026, 11:00 – 12:00) poza Twoją dostępnością."
    }


def test_started_windows_stay_locked_whatever_the_interviews(client, sql, ann, hr, java):
    # a window that began at 09:00 Warsaw today, 3 hours before "now"
    started = add_window(sql, ann, "2026-12-10T08:00:00Z", "2026-12-10T14:00:00Z")
    assert client.delete(f"{URL}/{started}").status_code == 400
    assert windows(sql) == [("2026-12-10T08:00:00Z", "2026-12-10T14:00:00Z")]


# --- the page -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lang", "legend"),
    [
        ("en", "Booked interview (cannot be changed)"),
        ("pl", "Zarezerwowana rozmowa (nie można zmienić)"),
    ],
)
def test_the_page_explains_the_blue_entries(client, ann, lang, legend):
    client.set_cookie("lang", lang)
    html = client.get("/interviewer").get_data(as_text=True)
    assert legend in html
    assert 'class="swatch swatch-interview"' in html


def test_the_script_loads_interviews_and_renders_them_as_text(client):
    script = client.get("/static/availability.js").get_data(as_text=True)
    assert '"/interviews"' in script
    assert "textContent" in script and "innerHTML" not in script  # candidate names are data
