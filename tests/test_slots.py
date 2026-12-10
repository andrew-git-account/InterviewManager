"""SP-005: HR search for free interview slots.

The clock is fixed at 2026-12-10 12:00 in Warsaw (11:00 UTC, winter time), so the range is
2026-12-10 to 2026-12-23. Windows and qualifications are inserted directly; the SP-004 rules that
keep real windows tidy are tested there, so these tests may also use windows the UI would refuse.
"""

import re
from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 12, 10, 11, 0, tzinfo=UTC)
SENIOR, REGULAR, JUNIOR = 1, 2, 3  # seeded in this order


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


def add_window(sql, user_id, start_utc, end_utc):
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (user_id, start_utc, end_utc),
    )


def search(client, area, level=SENIOR, minutes=60, name="Jan Kowalski", lang="en"):
    client.set_cookie("lang", lang)
    return client.get(
        "/hr", query_string={"name": name, "area": area, "seniority": level, "duration": minutes}
    )


def rows(response):
    """(date, time, interviewer) of every result row."""
    html = response.get_data(as_text=True)
    if 'id="slot-results"' not in html:
        return []
    body = html.split('id="slot-results"')[1]
    found = re.findall(
        r"<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*"
        r'(?:<td class="actions">.*?</td>\s*)?</tr>',
        body,
        re.S,
    )
    return [(day, time.replace("&ndash;", "–"), who) for day, time, who in found]


def times(response):
    return [time for _day, time, _who in rows(response)]


# --- which interviewers -----------------------------------------------------------------------


def test_only_interviewers_with_the_exact_pair_are_listed(client, hr, sql, java, make_interviewer):
    analyst = add_area(sql, "Business Analyst", "Analityk biznesowy")
    senior = make_interviewer("Ann Senior", java, SENIOR)
    junior = make_interviewer("Bob Junior", java, JUNIOR)
    other_area = make_interviewer("Cat Analyst", analyst, SENIOR)
    both = make_interviewer("Dan Both", java, SENIOR)
    sql(
        "INSERT INTO interviewer_qualifications (user_id, area_id, seniority_id) VALUES (?, ?, ?)",
        (both, analyst, JUNIOR),  # Dan's analyst/junior pair must not make him a Java/junior match
    )
    for user in (senior, junior, other_area, both):
        add_window(sql, user, "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z")
    assert [who for *_rest, who in rows(search(client, java, SENIOR))] == ["Ann Senior", "Dan Both"]
    assert [who for *_rest, who in rows(search(client, java, JUNIOR))] == ["Bob Junior"]
    assert [who for *_rest, who in rows(search(client, java, REGULAR))] == []


def test_windows_of_other_interviewers_do_not_leak(client, hr, sql, java, make_interviewer):
    qualified = make_interviewer("Ann", java, SENIOR)
    stranger = make_interviewer("Zed", java, JUNIOR)
    add_window(sql, qualified, "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z")
    add_window(sql, stranger, "2026-12-14T07:00:00Z", "2026-12-14T08:00:00Z")
    assert rows(search(client, java, SENIOR)) == [("Dec 14, 2026", "10:00 AM – 11:00 AM", "Ann")]


# --- which times ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [
        (30, ["10:00 – 10:30", "10:30 – 11:00", "11:00 – 11:30", "11:30 – 12:00"]),
        (60, ["10:00 – 11:00", "10:30 – 11:30", "11:00 – 12:00"]),
        (90, ["10:00 – 11:30", "10:30 – 12:00"]),
        (120, ["10:00 – 12:00"]),  # exactly as long as the window: one slot
    ],
)
def test_slots_start_every_30_minutes_and_fit_inside_the_window(
    client, hr, sql, java, make_interviewer, minutes, expected
):
    ann = make_interviewer("Ann", java, SENIOR)
    add_window(sql, ann, "2026-12-14T09:00:00Z", "2026-12-14T11:00:00Z")  # 10:00-12:00 Warsaw
    assert times(search(client, java, SENIOR, minutes, lang="pl")) == expected


def test_window_shorter_than_the_duration_offers_nothing(client, hr, sql, java, make_interviewer):
    ann = make_interviewer("Ann", java, SENIOR)
    add_window(sql, ann, "2026-12-14T09:00:00Z", "2026-12-14T10:30:00Z")  # 90 minutes
    response = search(client, java, SENIOR, 120)
    assert response.status_code == 200
    assert rows(response) == []
    assert "No free slots found for this area, seniority level and duration." in (
        response.get_data(as_text=True)
    )


def test_several_windows_of_one_interviewer_are_all_used(client, hr, sql, java, make_interviewer):
    ann = make_interviewer("Ann", java, SENIOR)
    add_window(sql, ann, "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z")
    add_window(sql, ann, "2026-12-15T13:00:00Z", "2026-12-15T14:00:00Z")
    assert rows(search(client, java, SENIOR, lang="pl")) == [
        ("14.12.2026", "10:00 – 11:00", "Ann"),
        ("15.12.2026", "14:00 – 15:00", "Ann"),
    ]


# --- the current time -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("now", "first", "last"),
    [
        (datetime(2026, 12, 10, 11, 10, tzinfo=UTC), "12:30", "17:00"),  # 12:10 -> next half hour
        (datetime(2026, 12, 10, 11, 10, 30, tzinfo=UTC), "12:30", "17:00"),  # seconds round up
        (datetime(2026, 12, 10, 11, 30, tzinfo=UTC), "12:30", "17:00"),  # exactly on a step
        (datetime(2026, 12, 10, 11, 31, tzinfo=UTC), "13:00", "17:00"),
    ],
)
def test_slots_start_at_the_next_grid_time_after_now(
    app, client, hr, sql, java, make_interviewer, now, first, last
):
    app.config["NOW"] = lambda: now
    ann = make_interviewer("Ann", java, SENIOR)
    # 09:00-18:00 Warsaw today: the window has already started.
    add_window(sql, ann, "2026-12-10T08:00:00Z", "2026-12-10T17:00:00Z")
    found = times(search(client, java, SENIOR, 60, lang="pl"))
    assert found[0].startswith(first)
    assert found[-1].startswith(last)
    assert all(not time < f"{first}" for time in found)


def test_start_exactly_now_is_offered_and_finished_windows_are_not(
    app, client, hr, sql, java, make_interviewer
):
    ann = make_interviewer("Ann", java, SENIOR)
    add_window(sql, ann, "2026-12-10T08:00:00Z", "2026-12-10T10:00:00Z")  # over by now
    add_window(sql, ann, "2026-12-10T10:00:00Z", "2026-12-10T11:30:00Z")  # ends 12:30
    assert times(search(client, java, SENIOR, 30, lang="pl")) == ["12:00 – 12:30"]
    assert times(search(client, java, SENIOR, 60, lang="pl")) == []


# --- the two-week range -----------------------------------------------------------------------


def test_last_day_of_the_range_is_offered_but_not_the_day_after(
    client, hr, sql, java, make_interviewer
):
    ann = make_interviewer("Ann", java, SENIOR)
    add_window(sql, ann, "2026-12-23T09:00:00Z", "2026-12-23T10:00:00Z")
    add_window(sql, ann, "2026-12-24T09:00:00Z", "2026-12-24T10:00:00Z")  # outside the range
    assert [day for day, *_rest in rows(search(client, java, SENIOR, lang="pl"))] == ["23.12.2026"]


def test_a_window_crossing_the_last_midnight_offers_only_starts_inside_the_range(
    client, hr, sql, java, make_interviewer
):
    ann = make_interviewer("Ann", java, SENIOR)
    add_window(sql, ann, "2026-12-23T21:00:00Z", "2026-12-24T01:00:00Z")  # 22:00 to 02:00 Warsaw
    found = rows(search(client, java, SENIOR, 60, lang="pl"))
    assert [(day, time) for day, time, _who in found] == [
        ("23.12.2026", "22:00 – 23:00"),
        ("23.12.2026", "22:30 – 23:30"),
        ("23.12.2026", "23:00 – 00:00"),
        ("23.12.2026", "23:30 – 00:30"),
    ]


# --- ordering and formatting ------------------------------------------------------------------


def test_results_are_ordered_by_date_then_time_then_interviewer_name(
    client, hr, sql, java, make_interviewer
):
    bob = make_interviewer("bob", java, SENIOR)  # lower case sorts with the others
    alice = make_interviewer("Alice", java, SENIOR)
    carol = make_interviewer("Carol", java, SENIOR)
    add_window(sql, bob, "2026-12-15T09:00:00Z", "2026-12-15T10:00:00Z")
    add_window(sql, alice, "2026-12-15T09:00:00Z", "2026-12-15T10:00:00Z")
    add_window(sql, carol, "2026-12-15T09:00:00Z", "2026-12-15T10:00:00Z")
    add_window(sql, carol, "2026-12-14T13:00:00Z", "2026-12-14T14:00:00Z")
    add_window(sql, bob, "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z")
    assert rows(search(client, java, SENIOR, lang="pl")) == [
        ("14.12.2026", "10:00 – 11:00", "bob"),
        ("14.12.2026", "14:00 – 15:00", "Carol"),
        ("15.12.2026", "10:00 – 11:00", "Alice"),
        ("15.12.2026", "10:00 – 11:00", "bob"),  # a lower-case name sorts among the others
        ("15.12.2026", "10:00 – 11:00", "Carol"),
    ]


def test_dates_and_times_follow_the_language(client, hr, sql, java, make_interviewer):
    ann = make_interviewer("Ann", java, SENIOR)
    add_window(sql, ann, "2026-12-14T12:00:00Z", "2026-12-14T13:00:00Z")  # 13:00-14:00 Warsaw
    assert rows(search(client, java, SENIOR, lang="en")) == [
        ("Dec 14, 2026", "1:00 PM – 2:00 PM", "Ann")
    ]
    assert rows(search(client, java, SENIOR, lang="pl")) == [("14.12.2026", "13:00 – 14:00", "Ann")]


def test_interviewer_names_are_escaped(client, hr, sql, java, make_interviewer):
    ann = make_interviewer("<b>Ann</b>", java, SENIOR)
    add_window(sql, ann, "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z")
    html = search(client, java, SENIOR).get_data(as_text=True)
    assert "&lt;b&gt;Ann&lt;/b&gt;" in html and "<b>Ann</b>" not in html


# --- the form ---------------------------------------------------------------------------------


def test_form_without_a_search_shows_defaults_and_no_results(client, hr, sql, java):
    client.set_cookie("lang", "en")
    response = client.get("/hr")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert '<option value="60" selected>1 hour</option>' in html
    assert 'id="slot-results"' not in html
    assert 'method="get"' in html


def test_selects_list_areas_and_levels_in_the_active_language_and_order(client, hr, sql):
    add_area(sql, "Zeta", "Alfa PL")
    add_area(sql, "Alpha", "Zulu PL")
    client.set_cookie("lang", "en")
    en = client.get("/hr").get_data(as_text=True)
    assert en.index(">Alpha</option>") < en.index(">Zeta</option>")
    client.set_cookie("lang", "pl")
    pl = client.get("/hr").get_data(as_text=True)
    assert pl.index(">Alfa PL</option>") < pl.index(">Zulu PL</option>")
    assert (
        pl.index(">Starszy</option>") < pl.index(">Średni</option>") < pl.index(">Młodszy</option>")
    )
    for label in ("30 minut", "1 godzina", "1,5 godziny", "2 godziny"):
        assert f">{label}</option>" in pl


def test_search_values_stay_in_the_form(client, hr, sql, java):
    other = add_area(sql, "Business Analyst", "Analityk biznesowy")
    response = search(client, other, JUNIOR, 90, name="  Jan Kowalski  ")
    html = response.get_data(as_text=True)
    assert 'value="Jan Kowalski"' in html  # trimmed
    assert f'<option value="{other}" selected>' in html
    assert f'<option value="{JUNIOR}" selected>' in html
    assert '<option value="90" selected>' in html


def test_candidate_name_is_escaped_in_the_form(client, hr, sql, java):
    html = search(client, java, name='"><script>x</script>').get_data(as_text=True)
    assert "<script>x</script>" not in html


@pytest.mark.parametrize(
    ("changes", "field", "message"),
    [
        ({"name": ""}, "name", "Name is required."),
        ({"name": "   "}, "name", "Name is required."),
        ({"name": "x" * 101}, "name", "Name must be at most 100 characters."),
        ({"area": ""}, "area", "Select an area."),
        ({"area": "999"}, "area", "Select an area."),
        ({"area": "abc"}, "area", "Select an area."),
        ({"seniority": ""}, "seniority", "Select a seniority level."),
        ({"seniority": "999"}, "seniority", "Select a seniority level."),
        ({"seniority": "abc"}, "seniority", "Select a seniority level."),
        ({"duration": "45"}, "duration", "Select a duration."),
        ({"duration": "150"}, "duration", "Select a duration."),
        ({"duration": "abc"}, "duration", "Select a duration."),
        ({"duration": ""}, "duration", "Select a duration."),
    ],
)
def test_invalid_input_shows_an_inline_error_and_no_results(
    client, hr, sql, java, make_interviewer, changes, field, message
):
    ann = make_interviewer("Ann", java, SENIOR)
    add_window(sql, ann, "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z")
    params = {"name": "Jan", "area": java, "seniority": SENIOR, "duration": 60, **changes}
    client.set_cookie("lang", "en")
    response = client.get("/hr", query_string=params)
    html = response.get_data(as_text=True)
    assert response.status_code == 400
    assert f'<span class="field-error" role="alert">{message}</span>' in html
    assert html.count('class="field-error"') == 1
    assert 'id="slot-results"' not in html


def test_missing_parameters_are_all_reported(client, hr, sql, java):
    client.set_cookie("lang", "pl")
    response = client.get("/hr", query_string={"name": ""})
    html = response.get_data(as_text=True)
    assert response.status_code == 400
    for message in (
        "Nazwa jest wymagana.",
        "Wybierz obszar.",
        "Wybierz poziom doświadczenia.",
    ):
        assert message in html


def test_without_areas_or_levels_a_message_replaces_the_form(client, hr, sql, java):
    client.set_cookie("lang", "en")
    sql("DELETE FROM seniority_levels")
    html = client.get("/hr").get_data(as_text=True)
    assert "There are no areas or seniority levels yet. Ask an administrator to add them." in html
    assert 'name="area"' not in html
    sql("DELETE FROM areas")
    assert 'name="area"' not in client.get("/hr").get_data(as_text=True)


def test_search_is_a_get_request(client, hr):
    assert client.post("/hr", data={"name": "Jan"}).status_code == 405


# --- access -----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["interviewer", "admin"])
def test_other_roles_get_403(client, sign_in, role):
    sign_in(role)
    assert client.get("/hr").status_code == 403
    assert client.get("/hr", query_string={"name": "Jan"}).status_code == 403


def test_signed_out_visitors_are_sent_to_login(client):
    response = client.get("/hr", query_string={"name": "Jan"})
    assert response.status_code == 302 and response.headers["Location"] == "/login"


# --- daylight saving --------------------------------------------------------------------------


def test_slots_skip_the_hour_that_does_not_exist(app, client, hr, sql, java, make_interviewer):
    app.config["NOW"] = lambda: datetime(2027, 3, 26, 8, 0, tzinfo=UTC)
    ann = make_interviewer("Ann", java, SENIOR)
    # The whole of 2027-03-28 in Warsaw: 23 hours, the clocks jump from 02:00 to 03:00.
    add_window(sql, ann, "2027-03-27T23:00:00Z", "2027-03-28T22:00:00Z")
    found = times(search(client, java, SENIOR, 60, lang="pl"))
    assert len(found) == 45  # a start every 30 minutes for 22 real hours, both ends included
    assert not any(time.startswith(("02:00", "02:30")) for time in found)
    assert "03:00 – 04:00" in found and "01:30 – 03:30" in found  # 01:30 CET + 1 h = 03:30 CEST


def test_the_repeated_hour_in_autumn_gives_two_equal_looking_rows(
    app, client, hr, sql, java, make_interviewer
):
    app.config["NOW"] = lambda: datetime(2027, 10, 29, 8, 0, tzinfo=UTC)
    ann = make_interviewer("Ann", java, SENIOR)
    # The whole of 2027-10-31 in Warsaw: 25 hours, 02:00-03:00 happens twice.
    add_window(sql, ann, "2027-10-30T22:00:00Z", "2027-10-31T23:00:00Z")
    found = times(search(client, java, SENIOR, 60, lang="pl"))
    assert len(found) == 49
    starting_at_two = [time for time in found if time.startswith("02:00")]
    # Known and accepted: the repeated hour gives two rows that start at "02:00", and the one
    # that spans the clock change even reads "02:00 – 02:00" (an hour long in real time).
    assert sorted(starting_at_two) == ["02:00 – 02:00", "02:00 – 03:00"]


# --- the search function itself ---------------------------------------------------------------


def test_find_slots_returns_utc_instants_and_interviewer(app, sql, java, make_interviewer):
    from datetime import timedelta

    from app import slots
    from app.db import get_db

    ann = make_interviewer("Ann", java, SENIOR)
    add_window(sql, ann, "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z")
    with app.app_context():
        found = slots.find_slots(get_db(), java, SENIOR, 60)
    assert len(found) == 1
    slot = found[0]
    assert slot.start == datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
    assert slot.end - slot.start == timedelta(hours=1)
    assert (slot.interviewer_id, slot.interviewer_name) == (ann, "Ann")
