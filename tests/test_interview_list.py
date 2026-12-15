"""SP-006: the read-only list of scheduled interviews for HR and admin.

The clock is fixed at 2026-12-10 12:00 in Warsaw (11:00 UTC), so "past" is relative to that.
Warsaw is UTC+1 in December: 23:00Z on the 13th is already 00:00 on the 14th locally.
"""

import html as htmllib
import re
from datetime import UTC, datetime

import pytest

URL = "/interviews"
NOW = datetime(2026, 12, 10, 11, 0, tzinfo=UTC)
SENIOR, REGULAR, JUNIOR = 1, 2, 3


@pytest.fixture(autouse=True)
def fixed_clock(app):
    app.config["NOW"] = lambda: NOW


@pytest.fixture
def people(make_user):
    return {
        "ann": make_user("Ann", "interviewer"),
        "bob": make_user("bob", "interviewer"),
        "hanna": make_user("Hanna", "hr"),
        "hugo": make_user("Hugo", "hr"),
    }


@pytest.fixture
def areas(sql):
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Java development', 'Programowanie w Javie')")
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Business Analyst', 'Analityk biznesowy')")
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Unused area', 'Nieużywany obszar')")
    return {"java": 1, "ba": 2, "unused": 3}


@pytest.fixture
def add(sql, people, areas):
    def _add(
        start,
        end,
        name="Jan Kowalski",
        interviewer="ann",
        booked_by="hanna",
        area="java",
        level=SENIOR,
    ):
        sql(
            "INSERT INTO interviews (candidate_name, area_id, seniority_id, status,"
            " created_by_id, created_at, interviewer_id, booked_by_id, start_utc, end_utc)"
            " VALUES (?, ?, ?, 'planned', ?, '2026-12-01T08:00:00Z', ?, ?, ?, ?)",
            (
                name,
                areas[area],
                level,
                people[booked_by],
                people[interviewer],
                people[booked_by],
                start,
                end,
            ),
        )

    return _add


def z(day, hh, mm=0):
    """A UTC instant text on the given December day."""
    return f"2026-12-{day:02d}T{hh:02d}:{mm:02d}:00Z"


def page(client, **params):
    return client.get(URL, query_string=params)


def table(response):
    """The data rows as lists of cell texts, plus whether each row is marked past."""
    body = response.get_data(as_text=True)
    out = []
    for attrs, row in re.findall(r"<tr([^>]*)>(.*?)</tr>", body.split("<tbody>")[-1], re.S):
        cells = [
            htmllib.unescape(re.sub(r"<[^>]+>", "", cell)).strip()
            for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        ]
        out.append((cells, 'class="past"' in attrs))
    return out


def candidates(response):
    return [cells[3] for cells, _past in table(response)]


@pytest.fixture
def hr(sign_in):
    return sign_in("hr")


# --- the list -----------------------------------------------------------------------------------


def test_row_shows_every_column_in_english(client, hr, add):
    client.set_cookie("lang", "en")
    add(z(14, 10), z(14, 11), booked_by="hugo")
    assert table(page(client)) == [
        (
            [
                "Dec 14, 2026",
                "11:00 AM – 12:00 PM",
                "1 hour",
                "Jan Kowalski",
                "Java development",
                "Senior",
                "Ann",
                "Hugo",
            ],
            False,
        )
    ]


def test_row_is_formatted_and_translated_in_polish(client, hr, add):
    client.set_cookie("lang", "pl")
    add(z(14, 10), z(14, 11, 30))
    ((cells, _past),) = table(page(client))
    assert cells[:3] == ["14.12.2026", "11:00 – 12:30", "1,5 godziny"]
    assert cells[4:6] == ["Programowanie w Javie", "Starszy"]
    assert cells[3] == "Jan Kowalski"  # names are data and stay as they are


@pytest.mark.parametrize(
    ("minutes", "english"),
    [
        (30, "30 minutes"),
        (60, "1 hour"),
        (90, "1 hour 30 minutes"),
        (120, "2 hours"),
        (45, "45 minutes"),
    ],
)
def test_duration_is_the_length_of_the_interview(client, hr, add, minutes, english):
    client.set_cookie("lang", "en")
    add(z(14, 10), z(14, 10 + minutes // 60, minutes % 60))
    assert table(page(client))[0][0][2] == english


def test_polish_duration_fallback_is_translated(client, hr, add):
    client.set_cookie("lang", "pl")
    add(z(14, 10), z(14, 10, 45))
    assert table(page(client))[0][0][2] == "45 min"


def test_every_interview_of_every_hr_user_is_listed(client, hr, add):
    add(z(14, 10), z(14, 11), name="One", booked_by="hanna")
    add(z(15, 10), z(15, 11), name="Two", booked_by="hugo")
    assert candidates(page(client)) == ["One", "Two"]


def test_sorted_by_start_then_interviewer_then_id(client, hr, add):
    add(z(16, 10), z(16, 11), name="late")
    add(z(14, 12), z(14, 13), name="tie-bob", interviewer="bob")
    add(z(14, 12), z(14, 13), name="tie-ann-2", interviewer="ann")
    add(z(14, 12), z(14, 13), name="tie-ann-3", interviewer="ann")
    add(z(12, 9), z(12, 10), name="early")
    assert candidates(page(client)) == ["early", "tie-ann-2", "tie-ann-3", "tie-bob", "late"]


def test_past_means_already_ended(client, hr, add):
    add(z(9, 10), z(9, 11), name="ended")  # yesterday
    add(z(10, 10), z(10, 11), name="ends-now")  # ends exactly at the fixed "now"
    add(z(10, 10), z(10, 12), name="running")  # started, still going
    add(z(10, 11), z(10, 12), name="starts-now")
    add(z(14, 10), z(14, 11), name="future")
    flags = {cells[3]: past for cells, past in table(page(client))}
    assert flags == {
        "ended": True,
        "ends-now": True,
        "running": False,
        "starts-now": False,
        "future": False,
    }


def test_candidate_names_are_escaped(client, hr, add):
    add(z(14, 10), z(14, 11), name="<b>Mallory</b>")
    body = page(client).get_data(as_text=True)
    assert "&lt;b&gt;Mallory&lt;/b&gt;" in body and "<b>Mallory</b>" not in body


def test_empty_list_says_so(client, hr):
    client.set_cookie("lang", "en")
    body = page(client).get_data(as_text=True)
    assert "No interviews have been scheduled yet." in body
    assert "<table" not in body


def test_empty_list_is_translated(client, hr):
    client.set_cookie("lang", "pl")
    assert "Nie zaplanowano jeszcze żadnych rozmów." in page(client).get_data(as_text=True)


def test_no_match_says_so_differently(client, hr, add):
    client.set_cookie("lang", "en")
    add(z(14, 10), z(14, 11))
    body = page(client, area="2").get_data(as_text=True)
    assert "No interviews match these filters." in body
    assert "No interviews have been scheduled yet." not in body and "<table" not in body


# --- filters ------------------------------------------------------------------------------------


@pytest.fixture
def mixed(add):
    add(z(12, 9), z(12, 10), name="java-ann-12", interviewer="ann", area="java")
    add(z(14, 9), z(14, 10), name="ba-ann-14", interviewer="ann", area="ba")
    add(z(14, 12), z(14, 13), name="java-bob-14", interviewer="bob", area="java")
    add(z(16, 9), z(16, 10), name="ba-bob-16", interviewer="bob", area="ba")


def test_filter_by_area(client, hr, mixed):
    assert candidates(page(client, area="1")) == ["java-ann-12", "java-bob-14"]
    assert candidates(page(client, area="2")) == ["ba-ann-14", "ba-bob-16"]


def test_filter_by_interviewer(client, hr, mixed, people):
    assert candidates(page(client, interviewer=people["bob"])) == ["java-bob-14", "ba-bob-16"]


def test_filter_by_date_range_with_open_ends(client, hr, mixed):
    assert candidates(page(client, date_from="2026-12-14")) == [
        "ba-ann-14",
        "java-bob-14",
        "ba-bob-16",
    ]
    assert candidates(page(client, date_to="2026-12-14")) == [
        "java-ann-12",
        "ba-ann-14",
        "java-bob-14",
    ]
    assert candidates(page(client, date_from="2026-12-13", date_to="2026-12-15")) == [
        "ba-ann-14",
        "java-bob-14",
    ]


def test_filters_combine(client, hr, mixed, people):
    assert candidates(
        page(client, date_from="2026-12-13", area="2", interviewer=people["ann"])
    ) == ["ba-ann-14"]
    assert candidates(page(client, date_to="2026-12-13", area="2")) == []
    assert candidates(
        page(client, date_from="2026-12-12", date_to="2026-12-14", interviewer=people["bob"])
    ) == ["java-bob-14"]


def test_blank_filters_mean_no_filter(client, hr, mixed):
    full = candidates(page(client))
    assert len(full) == 4
    assert candidates(page(client, date_from="", date_to="", area="", interviewer="")) == full


def test_dates_are_inclusive_and_may_be_the_same_day(client, hr, mixed):
    assert candidates(page(client, date_from="2026-12-14", date_to="2026-12-14")) == [
        "ba-ann-14",
        "java-bob-14",
    ]


def test_date_boundaries_follow_the_local_day_not_utc(client, hr, add):
    add(z(13, 22, 30), z(13, 23, 30), name="local-13th-23:30")
    add(z(13, 23), z(14, 0), name="local-14th-00:00")
    add(z(14, 22, 30), z(14, 23, 30), name="local-14th-23:30")
    add(z(14, 23), z(15, 0), name="local-15th-00:00")
    assert candidates(page(client, date_from="2026-12-14", date_to="2026-12-14")) == [
        "local-14th-00:00",
        "local-14th-23:30",
    ]
    assert candidates(page(client, date_to="2026-12-13")) == ["local-13th-23:30"]
    assert candidates(page(client, date_from="2026-12-15")) == ["local-15th-00:00"]


def test_date_boundaries_in_summer_time(client, hr, sql, people, areas):
    # Warsaw is UTC+2 in July: 22:00Z on 14 July is 00:00 on the 15th.
    for name, start, end in [
        ("july-14-late", "2027-07-14T21:30:00Z", "2027-07-14T21:59:00Z"),
        ("july-15-first", "2027-07-14T22:00:00Z", "2027-07-14T23:00:00Z"),
    ]:
        sql(
            "INSERT INTO interviews (candidate_name, area_id, seniority_id, status,"
            " created_by_id, created_at, interviewer_id, booked_by_id, start_utc, end_utc)"
            " VALUES (?, 1, 1, 'planned', ?, '2027-07-01T08:00:00Z', ?, ?, ?, ?)",
            (name, people["hanna"], people["ann"], people["hanna"], start, end),
        )
    assert candidates(page(client, date_from="2027-07-15", date_to="2027-07-15")) == [
        "july-15-first"
    ]
    assert candidates(page(client, date_to="2027-07-14")) == ["july-14-late"]


@pytest.mark.parametrize(
    "bad",
    [
        "abc",
        "2026-13-01",
        "2026-02-30",
        "20261214",
        "2026-1-5",
        "2026-12-14T10:00",
        "0000-01-01",
        "0001-01-01",
    ],
)
@pytest.mark.parametrize("field", ["date_from", "date_to"])
def test_invalid_dates_show_an_inline_error_and_no_list(client, hr, mixed, field, bad):
    client.set_cookie("lang", "en")
    response = page(client, **{field: bad})
    body = response.get_data(as_text=True)
    assert response.status_code == 400
    assert body.count("Enter a valid date.") == 1
    assert "<table" not in body and "No interviews" not in body
    assert f'name="{field}" value="{bad}"' in body  # the typed text stays in the field


def test_a_reversed_range_is_an_error_on_the_end_date(client, hr, mixed):
    client.set_cookie("lang", "en")
    response = page(client, date_from="2026-12-15", date_to="2026-12-14")
    body = response.get_data(as_text=True)
    assert response.status_code == 400
    assert "The end date must not be before the start date." in body
    assert "<table" not in body
    assert re.search(r'name="date_to"[^>]*>\s*<span class="field-error"', body)


def test_errors_are_translated(client, hr, mixed):
    client.set_cookie("lang", "pl")
    assert "Podaj prawidłową datę." in page(client, date_from="x").get_data(as_text=True)
    assert "Data końcowa nie może być wcześniejsza niż początkowa." in page(
        client, date_from="2026-12-15", date_to="2026-12-14"
    ).get_data(as_text=True)


@pytest.mark.parametrize("area", ["99", "abc", "-1", "1.5"])
def test_unknown_area_is_an_error(client, hr, mixed, area):
    client.set_cookie("lang", "en")
    response = page(client, area=area)
    assert response.status_code == 400
    assert "Select an area from the list." in response.get_data(as_text=True)
    assert "<table" not in response.get_data(as_text=True)


def test_interviewer_filter_accepts_only_interviewers(client, hr, mixed, people):
    client.set_cookie("lang", "en")
    for bad in ["99", "abc", str(people["hanna"]), "-1"]:
        response = page(client, interviewer=bad)
        assert response.status_code == 400, bad
        assert "Select an interviewer from the list." in response.get_data(as_text=True)


def test_filter_form_keeps_its_values_and_lists_everything(client, hr, mixed, people):
    client.set_cookie("lang", "en")
    body = page(
        client, date_from="2026-12-13", date_to="2026-12-15", area="2", interviewer=people["bob"]
    ).get_data(as_text=True)
    assert 'name="date_from" value="2026-12-13"' in body
    assert 'name="date_to" value="2026-12-15"' in body
    assert re.search(r'<option value="2" selected>Business Analyst</option>', body)
    assert re.search(rf'<option value="{people["bob"]}" selected>bob</option>', body)
    area_select = re.search(r'<select id="area".*?</select>', body, re.S).group(0)
    assert re.findall(r"<option[^>]*>(.*?)</option>", area_select) == [
        "All areas",
        "Business Analyst",
        "Java development",
        "Unused area",  # areas without interviews are offered too
    ]
    person_select = re.search(r'<select id="interviewer".*?</select>', body, re.S).group(0)
    assert re.findall(r"<option[^>]*>(.*?)</option>", person_select) == [
        "All interviewers",
        "Ann",
        "bob",
    ]  # interviewers only, no HR or admin users


def test_filter_form_is_a_get_form_with_a_clear_link(client, hr):
    client.set_cookie("lang", "en")
    body = page(client, area="1").get_data(as_text=True)
    assert re.search(r'<form method="get" action="/interviews"', body)
    assert re.search(r'<a class="btn btn-outline" href="/interviews">Clear</a>', body)


def test_area_names_in_the_filter_follow_the_language(client, hr, mixed):
    client.set_cookie("lang", "pl")
    assert "Analityk biznesowy" in page(client).get_data(as_text=True)


# --- access -------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["hr", "admin"])
def test_hr_and_admin_can_open_the_list(client, sign_in, role, add):
    sign_in(role)
    add(z(14, 10), z(14, 11))
    response = page(client)
    assert response.status_code == 200
    assert candidates(response) == ["Jan Kowalski"]


def test_interviewers_get_403(client, sign_in):
    sign_in("interviewer")
    assert page(client).status_code == 403


def test_signed_out_visitors_are_sent_to_login(client):
    response = page(client)
    assert response.status_code == 302 and response.headers["Location"] == "/login"


@pytest.mark.parametrize("role", ["hr", "admin"])
@pytest.mark.parametrize("method", ["post", "put", "delete", "patch"])
def test_the_list_cannot_be_changed(client, sign_in, role, method):
    sign_in(role)
    assert getattr(client, method)(URL).status_code == 405


@pytest.mark.parametrize("role", ["hr", "admin"])
def test_the_page_has_no_actions(client, sign_in, role, add):
    sign_in(role)
    add(z(14, 10), z(14, 11))
    body = page(client).get_data(as_text=True)
    assert set(re.findall(r'<form[^>]*action="([^"]*)"', body)) == {"/logout", "/interviews"}
    assert "btn-danger" not in body and 'class="actions"' not in body


def test_booking_is_still_for_hr_only(client, sign_in):
    sign_in("admin")
    assert client.post("/hr/candidates/1/book", data={}).status_code == 403


# --- navigation ---------------------------------------------------------------------------------


@pytest.mark.parametrize(("role", "home"), [("hr", "/hr"), ("admin", "/admin")])
def test_the_home_pages_link_to_the_list(client, sign_in, role, home):
    sign_in(role)
    client.set_cookie("lang", "en")
    assert 'href="/interviews">Scheduled interviews</a>' in client.get(home).get_data(as_text=True)


def test_the_interviewer_home_does_not(client, sign_in):
    sign_in("interviewer")
    assert 'href="/interviews"' not in client.get("/interviewer").get_data(as_text=True)


@pytest.mark.parametrize(("role", "home"), [("hr", "/hr"), ("admin", "/admin")])
def test_the_back_link_returns_to_the_role_home(client, sign_in, role, home):
    sign_in(role)
    assert f'<a class="back-link" href="{home}">' in page(client).get_data(as_text=True)


@pytest.mark.parametrize("lang", ["pl", "en"])
def test_the_page_is_in_the_active_language(client, hr, lang):
    client.set_cookie("lang", lang)
    body = page(client).get_data(as_text=True)
    heading = "Zaplanowane rozmowy" if lang == "pl" else "Scheduled interviews"
    assert f"<h1>{heading}</h1>" in body
