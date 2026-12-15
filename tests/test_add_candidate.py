"""SP-017: HR adds a candidate by hand, or presses the prototype-only import button.

Clock fixed at 2026-12-10 12:00 in Warsaw (11:00 UTC).
"""

import re
from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 12, 10, 11, 0, tzinfo=UTC)
NEW_URL = "/hr/candidates/new"
IMPORT_URL = "/hr/candidates/import"
IMPORT_EN = (
    "Importing candidates from an external system is not available in this prototype. "
    "Please add candidates manually."
)
IMPORT_PL = (
    "Import kandydatów z systemu zewnętrznego nie jest dostępny w tym prototypie. "
    "Dodaj kandydatów ręcznie."
)


@pytest.fixture(autouse=True)
def fixed_clock(app):
    app.config["NOW"] = lambda: NOW


@pytest.fixture
def hr(sign_in):
    return sign_in("hr")


@pytest.fixture
def areas(sql):
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Java development', 'Programowanie w Javie')")
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Business Analyst', 'Analityk biznesowy')")
    return {"java": 1, "ba": 2}


def records(sql):
    return sql(
        "SELECT candidate_name, area_id, seniority_id, status, created_by_id, created_at,"
        " interviewer_id, booked_by_id, start_utc, end_utc FROM interviews ORDER BY id"
    )


def add(client, name="Jan Kowalski", area=1, level=1, **extra):
    data = {"name": name, "area": area, "seniority": level, **extra}
    return client.post(NEW_URL, data=data)


# --- the HR page --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lang", "add_label", "import_label"),
    [
        ("en", "Add candidate", "Import from external system"),
        ("pl", "Dodaj kandydata", "Importuj z systemu zewnętrznego"),
    ],
)
def test_the_hr_page_offers_both_ways(client, hr, lang, add_label, import_label):
    client.set_cookie("lang", lang)
    body = client.get("/hr").get_data(as_text=True)
    assert f'<a class="btn" href="{NEW_URL}">{add_label}</a>' in body
    form = re.search(
        rf'<form class="inline-form" method="post" action="{IMPORT_URL}">(.*?)</form>', body, re.S
    )
    assert form and import_label in form.group(1)


# --- the form -----------------------------------------------------------------------------------


def test_the_form_lists_all_areas_and_levels_in_the_active_language(client, hr, areas):
    client.set_cookie("lang", "en")
    body = client.get(NEW_URL).get_data(as_text=True)
    assert 'name="name"' in body and 'maxlength="100"' in body
    area_select = re.search(r'<select id="area".*?</select>', body, re.S).group(0)
    assert re.findall(r"<option[^>]*>(.*?)</option>", area_select) == [
        "Business Analyst",
        "Java development",
    ]
    level_select = re.search(r'<select id="seniority".*?</select>', body, re.S).group(0)
    assert re.findall(r"<option[^>]*>(.*?)</option>", level_select) == [
        "Senior",
        "Regular",
        "Junior",
    ]
    client.set_cookie("lang", "pl")
    body = client.get(NEW_URL).get_data(as_text=True)
    assert "Analityk biznesowy" in body and "Starszy" in body and "Dodaj kandydata" in body


def test_the_form_has_a_way_back(client, hr, areas):
    body = client.get(NEW_URL).get_data(as_text=True)
    assert 'class="back-link" href="/hr"' in body
    assert re.search(r'<a class="btn btn-outline" href="/hr">', body)


def test_without_areas_the_form_says_so(client, hr, sql):
    client.set_cookie("lang", "en")
    body = client.get(NEW_URL).get_data(as_text=True)
    assert "There are no areas or seniority levels yet." in body
    assert f'action="{NEW_URL}"' not in body
    assert add(client).status_code == 400  # and a post cannot create anything either
    assert records(sql) == []


# --- creating -----------------------------------------------------------------------------------


def test_a_valid_form_creates_a_new_candidate(client, hr, sql, areas):
    response = add(client, name="Jan Kowalski", area=areas["ba"], level=2)
    assert response.status_code == 302
    assert response.headers["Location"] == "/hr?status=new"
    assert records(sql) == [
        ("Jan Kowalski", 2, 2, "new", hr, "2026-12-10T11:00:00Z", None, None, None, None)
    ]


def test_the_candidate_appears_on_the_new_tab_with_a_confirmation(client, hr, areas):
    client.set_cookie("lang", "en")
    body = add(client, name="Jan Kowalski").headers["Location"]
    page = client.get(body).get_data(as_text=True)
    assert "Candidate added: Jan Kowalski." in page
    assert re.search(r'class="flash flash-success"', page)
    card = page.split('id="candidates"')[1].split("</section>")[0]
    assert "Jan Kowalski" in card and "badge-status-new" in card
    assert re.search(r'aria-current="page">New <span class="count">1</span>', card)


def test_the_confirmation_is_translated(client, hr, areas):
    client.set_cookie("lang", "pl")
    page = client.get(add(client).headers["Location"]).get_data(as_text=True)
    assert "Dodano kandydata: Jan Kowalski." in page


def test_the_name_is_trimmed_and_duplicates_are_allowed(client, hr, sql, areas):
    add(client, name="  Jan Kowalski  ")
    add(client, name="Jan Kowalski")
    assert [row[0] for row in records(sql)] == ["Jan Kowalski", "Jan Kowalski"]


def test_a_name_of_exactly_100_characters_is_accepted(client, hr, sql, areas):
    assert add(client, name="x" * 100).status_code == 302
    assert len(records(sql)) == 1


def test_the_confirmation_and_form_escape_the_name(client, hr, sql, areas):
    page = client.get(add(client, name="<b>Mallory</b>").headers["Location"]).get_data(as_text=True)
    assert "&lt;b&gt;Mallory&lt;/b&gt;" in page and "<b>Mallory</b>" not in page


# --- validation ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("data", "field", "message"),
    [
        ({"name": ""}, "name", "Name is required."),
        ({"name": "   "}, "name", "Name is required."),
        ({"name": "x" * 101}, "name", "Name must be at most 100 characters."),
        ({"area": ""}, "area", "Select an area."),
        ({"area": "99"}, "area", "Select an area."),
        ({"area": "abc"}, "area", "Select an area."),
        ({"seniority": ""}, "seniority", "Select a seniority level."),
        ({"seniority": "99"}, "seniority", "Select a seniority level."),
        ({"seniority": "x"}, "seniority", "Select a seniority level."),
    ],
)
def test_invalid_input_shows_an_inline_error_and_creates_nothing(
    client, hr, sql, areas, data, field, message
):
    client.set_cookie("lang", "en")
    form = {"name": "Jan Kowalski", "area": 1, "seniority": 1, **data}
    response = client.post(NEW_URL, data=form)
    body = response.get_data(as_text=True)
    assert response.status_code == 400
    assert re.search(
        rf'has-error">\s*<label for="{field}">.*?field-error" role="alert">{re.escape(message)}',
        body,
        re.S,
    )
    assert records(sql) == []


def test_all_errors_are_shown_together_and_the_typed_values_stay(client, hr, sql, areas):
    response = client.post(NEW_URL, data={"name": "", "area": "99", "seniority": "99"})
    assert response.get_data(as_text=True).count('class="field-error"') == 3
    response = client.post(NEW_URL, data={"name": 'A "quote" <i>', "area": "2", "seniority": ""})
    body = response.get_data(as_text=True)
    assert 'value="A &#34;quote&#34; &lt;i&gt;"' in body
    assert '<option value="2" selected>' in body
    assert records(sql) == []


def test_the_errors_are_translated(client, hr, areas):
    client.set_cookie("lang", "pl")
    body = client.post(NEW_URL, data={"name": "", "area": "", "seniority": ""}).get_data(
        as_text=True
    )
    assert "Nazwa jest wymagana." in body
    assert "Wybierz obszar." in body and "Wybierz poziom doświadczenia." in body


# --- the import button --------------------------------------------------------------------------


@pytest.mark.parametrize(("lang", "message"), [("en", IMPORT_EN), ("pl", IMPORT_PL)])
def test_import_only_shows_a_polite_message(client, hr, sql, areas, lang, message):
    client.set_cookie("lang", lang)
    add(client, name="Existing")
    before = records(sql)
    response = client.post(IMPORT_URL)
    assert response.status_code == 302 and response.headers["Location"] == "/hr"
    page = client.get("/hr").get_data(as_text=True)
    assert message in page
    assert 'class="flash flash-info"' in page
    assert records(sql) == before  # nothing was created or changed


def test_import_works_with_no_data_at_all(client, hr, sql):
    assert client.post(IMPORT_URL).status_code == 302
    assert records(sql) == []


def test_the_import_address_does_not_answer_a_get(client, hr):
    assert client.get(IMPORT_URL).status_code == 405


# --- access -------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["admin", "interviewer"])
def test_other_roles_get_403_and_create_nothing(client, sign_in, sql, areas, role):
    sign_in(role)
    assert client.get(NEW_URL).status_code == 403
    assert add(client).status_code == 403
    assert client.post(IMPORT_URL).status_code == 403
    assert records(sql) == []


def test_signed_out_visitors_are_sent_to_login(client, sql, areas):
    for response in (client.get(NEW_URL), add(client), client.post(IMPORT_URL)):
        assert response.status_code == 302 and response.headers["Location"] == "/login"
    assert records(sql) == []
