"""SP-011 and SP-018: HR books an interview for a candidate.

The clock is fixed at 2026-12-10 12:00 in Warsaw (11:00 UTC, winter time). The interviewer "Ann"
holds Java development / Senior and is available 2026-12-14 10:00-12:00 Warsaw time
(09:00-11:00 UTC), so 60-minute slots start at 09:00Z, 09:30Z and 10:00Z.
"""

import re
import sqlite3
import threading
from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 12, 10, 11, 0, tzinfo=UTC)
SENIOR, REGULAR, JUNIOR = 1, 2, 3
GONE = "That time is no longer available. Please choose another."
FIRST = "2026-12-14T09:00:00Z"


@pytest.fixture(autouse=True)
def fixed_clock(app):
    app.config["NOW"] = lambda: NOW


@pytest.fixture
def hr(sign_in):
    return sign_in("hr")


@pytest.fixture
def java(sql):
    return add_area(sql, "Java development", "Programowanie w Javie")


def add_area(sql, name_en, name_pl):
    sql("INSERT INTO areas (name_en, name_pl) VALUES (?, ?)", (name_en, name_pl))
    return sql("SELECT id FROM areas WHERE name_en = ?", (name_en,))[0][0]


def add_window(sql, user_id, start_utc, end_utc):
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (user_id, start_utc, end_utc),
    )


@pytest.fixture
def make_interviewer(make_user, sql):
    def _make(name, area, *levels):
        user_id = make_user(name, "interviewer")
        for level in levels:
            sql(
                "INSERT INTO interviewer_qualifications (user_id, area_id, seniority_id)"
                " VALUES (?, ?, ?)",
                (user_id, area, level),
            )
        return user_id

    return _make


@pytest.fixture
def ann(sql, java, make_interviewer):
    user_id = make_interviewer("Ann", java, SENIOR)
    add_window(sql, user_id, "2026-12-14T09:00:00Z", "2026-12-14T11:00:00Z")
    return user_id


def new_candidate(client, area, level=SENIOR, name="Jan Kowalski", status="new"):
    """Insert a candidate (an unplanned record) for the HR user and return its id."""
    con = sqlite3.connect(client.application.config["DATABASE"])
    try:
        (hr_id,) = con.execute("SELECT id FROM users WHERE role = 'hr' ORDER BY id").fetchone()
        cur = con.execute(
            "INSERT INTO interviews (candidate_name, area_id, seniority_id, status, created_by_id,"
            " created_at) VALUES (?, ?, ?, ?, ?, '2026-12-01T08:00:00Z')",
            (name, area, level, status, hr_id),
        )
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def fields(interviewer, start=FIRST, minutes=60):
    data = {"duration": minutes, "start": start}
    if interviewer is not None:
        data["interviewer"] = interviewer
    return data


def book(client, area, interviewer, lang="en", follow=False, candidate=None, **rest):
    """Book a slot for a candidate (a fresh new one for this area and level unless given)."""
    if candidate is None:
        candidate = new_candidate(
            client, area, rest.pop("level", SENIOR), rest.pop("name", "Jan Kowalski")
        )
    client.set_cookie("lang", lang)
    return client.post(
        f"/hr/candidates/{candidate}/book",
        data=fields(interviewer, **rest),
        follow_redirects=follow,
    )


def stored(sql):
    """The records that hold an interview (new candidates have none)."""
    return sql(
        "SELECT candidate_name, interviewer_id, booked_by_id, area_id, seniority_id,"
        " start_utc, end_utc FROM interviews WHERE start_utc IS NOT NULL ORDER BY start_utc, id"
    )


def search_times(client, area, level=SENIOR, minutes=60):
    candidate = new_candidate(client, area, level)
    client.set_cookie("lang", "pl")
    response = client.get(f"/hr/candidates/{candidate}/arrange", query_string={"duration": minutes})
    html = response.get_data(as_text=True)
    if 'id="slot-results"' not in html:
        return []
    body = html.split('id="slot-results"')[1]
    return [
        time.replace("&ndash;", "–")
        for time in re.findall(r"<tr>\s*<td>[^<]*</td>\s*<td>(.*?)</td>", body, re.S)
    ]


# --- a successful booking -----------------------------------------------------------------------


def test_booking_stores_the_interview(client, hr, sql, java, ann):
    response = book(client, java, ann, name="Jan Kowalski")
    assert response.status_code == 302
    assert stored(sql) == [
        ("Jan Kowalski", ann, hr, java, SENIOR, "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z")
    ]


def test_booking_makes_the_existing_record_planned_and_keeps_its_candidate_fields(
    client, hr, sql, java, ann
):
    candidate = new_candidate(client, java, name="Jan Kowalski")
    book(client, java, ann, candidate=candidate)
    assert sql(
        "SELECT id, status, created_by_id, booked_by_id, created_at, interviewer_id, area_id,"
        " seniority_id FROM interviews"
    ) == [(candidate, "planned", hr, hr, "2026-12-01T08:00:00Z", ann, java, SENIOR)]


def test_booking_records_who_booked_it_when_another_hr_user_booked(
    client, hr, sql, java, ann, make_user
):
    candidate = new_candidate(client, java)
    hugo = make_user("Hugo", "hr")
    client.post("/login", data={"user_id": hugo})
    book(client, java, ann, candidate=candidate)
    assert sql("SELECT created_by_id, booked_by_id FROM interviews") == [(hr, hugo)]


def test_booking_stores_the_chosen_duration_area_and_level(client, hr, sql, make_interviewer, java):
    analyst = add_area(sql, "Business Analyst", "Analityk biznesowy")
    zed = make_interviewer("Zed", analyst, REGULAR, JUNIOR)
    add_window(sql, zed, "2026-12-15T09:00:00Z", "2026-12-15T12:00:00Z")
    book(client, analyst, zed, level=JUNIOR, minutes=120, start="2026-12-15T09:30:00Z")
    assert stored(sql) == [
        ("Jan Kowalski", zed, hr, analyst, JUNIOR, "2026-12-15T09:30:00Z", "2026-12-15T11:30:00Z")
    ]


def test_a_successful_booking_goes_to_the_planned_tab(client, hr, java, ann):
    response = book(client, java, ann, minutes=90)
    assert response.status_code == 302 and response.headers["Location"] == "/hr?status=planned"


@pytest.mark.parametrize(
    ("lang", "message"),
    [
        (
            "en",
            "Interview booked: Jan Kowalski with Ann on Dec 14, 2026, "
            "10:00 AM – 11:00 AM (1 hour).",
        ),
        (
            "pl",
            "Zarezerwowano rozmowę: Jan Kowalski z osobą prowadzącą Ann, 14.12.2026, "
            "10:00 – 11:00 (1 godzina).",
        ),
    ],
)
def test_confirmation_names_candidate_interviewer_date_time_and_duration(
    client, hr, java, ann, lang, message
):
    html = book(client, java, ann, lang=lang, follow=True).get_data(as_text=True)
    assert message in html
    assert 'class="flash flash-success"' in html


def test_candidate_name_is_escaped_in_the_confirmation(client, hr, java, ann):
    html = book(client, java, ann, name="<b>x</b>", follow=True).get_data(as_text=True)
    assert "&lt;b&gt;x&lt;/b&gt;" in html and "<b>x</b>" not in html


def test_every_result_row_has_a_book_form_for_the_candidate(client, hr, java, ann):
    client.set_cookie("lang", "en")
    candidate = new_candidate(client, java)
    html = client.get(
        f"/hr/candidates/{candidate}/arrange", query_string={"duration": 90}
    ).get_data(as_text=True)
    assert html.count(f'action="/hr/candidates/{candidate}/book"') == 2  # 09:00Z and 09:30Z
    assert f'name="interviewer" value="{ann}"' in html
    assert 'name="start" value="2026-12-14T09:30:00Z"' in html
    assert html.count('name="duration" value="90"') == 2
    assert html.count(">Book</button>") == 2
    assert 'name="name"' not in html and 'name="area"' not in html  # the candidate decides these


# --- what the search offers afterwards ----------------------------------------------------------


def test_overlapping_times_disappear_and_the_adjacent_one_stays(client, hr, sql, java, ann):
    assert search_times(client, java) == ["10:00 – 11:00", "10:30 – 11:30", "11:00 – 12:00"]
    book(client, java, ann, start=FIRST)  # 10:00-11:00 Warsaw
    assert search_times(client, java) == ["11:00 – 12:00"]  # 10:30 overlaps, 11:00 only touches
    assert search_times(client, java, minutes=30) == ["11:00 – 11:30", "11:30 – 12:00"]


def test_a_later_interview_leaves_the_slot_that_ends_when_it_starts(client, hr, java, ann):
    book(client, java, ann, start="2026-12-14T10:00:00Z")  # 11:00-12:00 Warsaw
    assert search_times(client, java) == ["10:00 – 11:00"]


def test_other_interviewers_and_windows_are_unaffected(
    client, hr, sql, java, ann, make_interviewer
):
    bob = make_interviewer("Bob", java, SENIOR)
    add_window(sql, bob, "2026-12-14T09:00:00Z", "2026-12-14T11:00:00Z")
    windows = sql("SELECT user_id, start_utc, end_utc FROM availability_windows ORDER BY id")
    book(client, java, ann)
    found = search_times(client, java)
    assert found.count("10:00 – 11:00") == 1  # Bob's still there, Ann's is gone
    assert found.count("10:30 – 11:30") == 1 and found.count("11:00 – 12:00") == 2
    assert (
        sql("SELECT user_id, start_utc, end_utc FROM availability_windows ORDER BY id") == windows
    )


# --- refused bookings ---------------------------------------------------------------------------


@pytest.fixture
def refused(client, hr, sql, java, ann, make_interviewer, make_user):
    """Post a booking that must be refused and return the page the HR user is sent back to."""
    other_level = make_interviewer("Cat", java, JUNIOR)
    add_window(sql, other_level, "2026-12-14T09:00:00Z", "2026-12-14T11:00:00Z")
    add_window(sql, ann, "2026-12-10T08:00:00Z", "2026-12-10T17:00:00Z")  # today, partly past
    add_window(sql, ann, "2026-12-24T09:00:00Z", "2026-12-24T11:00:00Z")  # outside the range
    ids = {"ann": ann, "cat": other_level, "hr": hr, "none": None, "missing": 999, "text": "abc"}

    def _refused(who="ann", **rest):
        response = book(client, java, ids[who], follow=True, **rest)
        assert response.status_code == 200
        return response.get_data(as_text=True)

    return _refused


@pytest.mark.parametrize(
    "case",
    [
        {"who": "none"},
        {"who": "missing"},
        {"who": "text"},
        {"who": "hr"},  # a user that is not an interviewer
        {"who": "cat"},  # an interviewer without the Java / Senior pair
        {"start": "2026-12-14T09:15:00Z"},  # off the 30-minute grid
        {"start": "2026-12-14T09:00:30Z"},
        {"start": "2026-12-10T09:00:00Z"},  # 10:00 Warsaw today: already past
        {"start": "2026-12-24T09:00:00Z"},  # outside the 14 days
        {"start": "2026-12-14T10:30:00Z"},  # would end after the window
        {"start": "2026-12-15T09:00:00Z"},  # no window that day
        {"start": "2026-12-14T08:30:00Z"},  # starts before the window
        {"start": ""},
        {"start": "nope"},
        {"start": "2026-12-14T09:00:00"},  # not a UTC instant
        {"start": "2026-12-14T10:00:00+01:00"},
        {"minutes": 120, "start": "2026-12-14T09:30:00Z"},  # 2 hours do not fit from 10:30
    ],
)
def test_a_refused_booking_stores_nothing_and_shows_the_results_again(refused, sql, case):
    html = refused(**case)
    assert GONE in html
    assert 'class="flash flash-error"' in html
    assert 'id="slot-results"' in html
    assert stored(sql) == []


def test_missing_start_parameter_is_refused(client, hr, sql, java, ann):
    data = fields(ann)
    del data["start"]
    client.set_cookie("lang", "en")
    candidate = new_candidate(client, java)
    html = client.post(
        f"/hr/candidates/{candidate}/book", data=data, follow_redirects=True
    ).get_data(as_text=True)
    assert GONE in html and stored(sql) == []
    assert sql("SELECT status FROM interviews") == [("new",)]


def test_refusal_message_is_translated(client, hr, java, ann):
    html = book(client, java, ann, lang="pl", start="2026-12-14T09:15:00Z", follow=True).get_data(
        as_text=True
    )
    assert "Ten termin nie jest już dostępny. Wybierz inny." in html


def test_an_invalid_duration_shows_an_inline_error_and_books_nothing(client, hr, sql, java, ann):
    candidate = new_candidate(client, java)
    client.set_cookie("lang", "en")
    response = client.post(
        f"/hr/candidates/{candidate}/book", data=fields(ann, minutes=45), follow_redirects=True
    )
    assert response.status_code == 400
    assert '<span class="field-error" role="alert">Select a duration.</span>' in response.get_data(
        as_text=True
    )
    assert stored(sql) == [] and sql("SELECT status FROM interviews") == [("new",)]


def test_an_unknown_candidate_gives_404(client, hr, sql, java, ann):
    assert client.post("/hr/candidates/999/book", data=fields(ann)).status_code == 404
    assert client.get("/hr/candidates/999/arrange").status_code == 404
    assert stored(sql) == []


# --- two bookings for the same time -------------------------------------------------------------


def test_the_same_slot_cannot_be_booked_twice(client, hr, sql, java, ann):
    assert "Interview booked" in book(client, java, ann, follow=True).get_data(as_text=True)
    html = book(client, java, ann, name="Someone Else", follow=True).get_data(as_text=True)
    assert GONE in html and 'id="slot-results"' in html
    assert [row[0] for row in stored(sql)] == ["Jan Kowalski"]


def test_an_overlapping_slot_cannot_be_booked_after_one_booking(client, hr, sql, java, ann):
    book(client, java, ann, start="2026-12-14T09:00:00Z")
    for start in ("2026-12-14T09:30:00Z", "2026-12-14T09:00:00Z"):
        assert GONE in book(client, java, ann, start=start, follow=True).get_data(as_text=True)
    # a shorter or longer interview over the same time is refused too
    assert GONE in book(client, java, ann, minutes=30, follow=True).get_data(as_text=True)
    assert len(stored(sql)) == 1
    # but the slot that starts when the first interview ends is fine
    assert book(client, java, ann, start="2026-12-14T10:00:00Z").status_code == 302
    assert [row[5] for row in stored(sql)] == ["2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z"]


def test_two_simultaneous_bookings_of_one_slot_produce_one_interview(app, hr, sql, java, ann):
    barrier = threading.Barrier(2)
    outcomes = []
    candidates = [new_candidate(app.test_client(), java, name=f"Candidate {n}") for n in (1, 2)]

    def attempt(candidate):
        client = app.test_client()
        client.post("/login", data={"user_id": hr})
        barrier.wait()
        response = client.post(f"/hr/candidates/{candidate}/book", data=fields(ann))
        outcomes.append(response.status_code)

    threads = [threading.Thread(target=attempt, args=(c,)) for c in candidates]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert outcomes == [302, 302]  # both are sent back; one of them with an error
    assert len(stored(sql)) == 1
    assert sorted(row[0] for row in sql("SELECT status FROM interviews")) == ["new", "planned"]


def test_two_simultaneous_bookings_for_one_candidate_produce_one_interview(app, hr, sql, java, ann):
    barrier = threading.Barrier(2)
    (candidate,) = [new_candidate(app.test_client(), java)]

    def attempt(start):
        client = app.test_client()
        client.post("/login", data={"user_id": hr})
        barrier.wait()
        client.post(f"/hr/candidates/{candidate}/book", data=fields(ann, start=start))

    threads = [
        threading.Thread(target=attempt, args=(start,))
        for start in ("2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z")
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(stored(sql)) == 1
    assert sql("SELECT status FROM interviews") == [("planned",)]


# --- one candidate, one interview ---------------------------------------------------------------

NOT_NEW = "An interview can only be arranged for a new candidate."


def test_a_planned_candidate_cannot_be_booked_again(client, hr, sql, java, ann):
    candidate = new_candidate(client, java)
    assert book(client, java, ann, candidate=candidate).status_code == 302
    before = stored(sql)
    response = book(client, java, ann, candidate=candidate, start="2026-12-14T10:00:00Z")
    assert response.status_code == 302 and response.headers["Location"] == "/hr"
    html = book(
        client, java, ann, candidate=candidate, start="2026-12-14T10:00:00Z", follow=True
    ).get_data(as_text=True)
    assert NOT_NEW in html and 'class="flash flash-error"' in html
    assert stored(sql) == before  # the second, still free, slot was not used
    assert search_times(client, java) == ["11:00 – 12:00"]  # the slot we tried is still free


@pytest.mark.parametrize("status", ["done", "cancelled"])
def test_done_and_cancelled_candidates_cannot_be_booked(client, hr, sql, java, ann, status):
    candidate = new_candidate(client, java)
    if status == "cancelled":
        sql("UPDATE interviews SET status = 'cancelled' WHERE id = ?", (candidate,))
    else:
        book(client, java, ann, candidate=candidate, start="2026-12-14T10:00:00Z")
        sql("UPDATE interviews SET status = 'done' WHERE id = ?", (candidate,))
    before = sql("SELECT * FROM interviews")
    html = book(client, java, ann, candidate=candidate, follow=True).get_data(as_text=True)
    assert NOT_NEW in html
    assert sql("SELECT * FROM interviews") == before


def test_booking_one_candidate_leaves_the_others_alone(client, hr, sql, java, ann):
    first = new_candidate(client, java, name="First")
    second = new_candidate(client, java, name="Second")
    book(client, java, ann, candidate=first)
    assert sql("SELECT id, status FROM interviews ORDER BY id") == [
        (first, "planned"),
        (second, "new"),
    ]


def test_the_message_for_a_candidate_who_is_not_new_is_translated(client, hr, java, ann):
    candidate = new_candidate(client, java)
    book(client, java, ann, candidate=candidate)
    html = book(client, java, ann, lang="pl", candidate=candidate, follow=True).get_data(
        as_text=True
    )
    assert "Rozmowę można umówić tylko dla nowego kandydata." in html


# --- foreign keys: what an interview protects ---------------------------------------------------


@pytest.fixture
def booked(client, hr, sql, java, ann):
    book(client, java, ann)
    assert len(stored(sql)) == 1
    sql("DELETE FROM availability_windows")  # so only the interview can be what refuses below
    return {"hr": hr, "ann": ann, "java": java}


@pytest.fixture
def admin(app, sql):
    client = app.test_client()
    admin_id = sql("SELECT id FROM users WHERE role = 'admin'")[0][0]
    assert client.post("/login", data={"user_id": admin_id}).status_code == 302
    return client


def test_an_interviewer_with_interviews_cannot_be_deleted_or_change_role(admin, sql, booked):
    admin.post(f"/admin/users/{booked['ann']}/delete")
    assert sql("SELECT COUNT(*) FROM users WHERE id = ?", (booked["ann"],)) == [(1,)]
    response = admin.post(f"/admin/users/{booked['ann']}/edit", data={"name": "Ann", "role": "hr"})
    assert response.status_code == 400
    assert sql("SELECT role FROM users WHERE id = ?", (booked["ann"],)) == [("interviewer",)]


def test_an_hr_user_with_interviews_cannot_be_deleted(admin, sql, booked):
    admin.post(f"/admin/users/{booked['hr']}/delete")
    assert sql("SELECT COUNT(*) FROM users WHERE id = ?", (booked["hr"],)) == [(1,)]


def test_an_area_used_by_an_interview_cannot_be_deleted(admin, sql, booked):
    admin.post(f"/admin/areas/{booked['java']}/delete")
    assert sql("SELECT COUNT(*) FROM areas WHERE id = ?", (booked["java"],)) == [(1,)]


def test_a_level_used_by_an_interview_cannot_be_deleted(admin, sql, booked):
    admin.post(f"/admin/seniority-levels/{SENIOR}/delete")
    assert sql("SELECT COUNT(*) FROM seniority_levels WHERE id = ?", (SENIOR,)) == [(1,)]
    admin.post(f"/admin/seniority-levels/{JUNIOR}/delete")  # an unused level can still go
    assert sql("SELECT COUNT(*) FROM seniority_levels WHERE id = ?", (JUNIOR,)) == [(0,)]


# --- access -------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["interviewer", "admin"])
def test_other_roles_cannot_book(client, sign_in, sql, java, ann, make_user, role):
    make_user("Hanna", "hr")
    candidate = new_candidate(client, java)
    sign_in(role)
    response = client.post(f"/hr/candidates/{candidate}/book", data=fields(ann))
    assert response.status_code == 403
    assert client.get(f"/hr/candidates/{candidate}/arrange").status_code == 403
    assert stored(sql) == [] and sql("SELECT status FROM interviews") == [("new",)]


def test_signed_out_visitors_are_sent_to_login(client, sql, java, ann, make_user):
    make_user("Hanna", "hr")
    candidate = new_candidate(client, java)
    for response in (
        client.post(f"/hr/candidates/{candidate}/book", data=fields(ann)),
        client.get(f"/hr/candidates/{candidate}/arrange"),
    ):
        assert response.status_code == 302 and response.headers["Location"] == "/login"
    assert stored(sql) == []


def test_booking_needs_a_post(client, hr):
    assert client.get("/hr/candidates/1/book").status_code == 405


def test_the_old_name_based_booking_is_gone(client, hr, java, ann):
    assert client.post("/hr/book", data={"name": "Jan", "area": java}).status_code == 404


# --- daylight saving ----------------------------------------------------------------------------


def test_the_two_occurrences_of_the_repeated_hour_are_booked_separately(
    app, client, hr, sql, java, make_interviewer
):
    app.config["NOW"] = lambda: datetime(2027, 10, 29, 8, 0, tzinfo=UTC)
    ann = make_interviewer("Ann", java, SENIOR)
    # All of 2027-10-31 in Warsaw: 25 hours, and 02:00-03:00 happens twice (00:00Z and 01:00Z).
    add_window(sql, ann, "2027-10-30T22:00:00Z", "2027-10-31T23:00:00Z")
    assert book(client, java, ann, start="2027-10-31T00:00:00Z").status_code == 302
    assert len(stored(sql)) == 1
    # the second 02:00 (01:00Z) starts when the first interview ends, so it is still free
    assert book(client, java, ann, start="2027-10-31T01:00:00Z").status_code == 302
    assert [row[5] for row in stored(sql)] == ["2027-10-31T00:00:00Z", "2027-10-31T01:00:00Z"]
