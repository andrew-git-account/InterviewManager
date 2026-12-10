"""Admin screens for areas and seniority levels (SP-002); the same rules apply to both."""

import pytest

from app import create_app

KINDS = [("areas", "areas"), ("seniority-levels", "seniority_levels")]
KIND_SLUGS = [slug for slug, _table in KINDS]


def create(client, slug, name_en, name_pl):
    return client.post(f"/admin/{slug}", data={"name_en": name_en, "name_pl": name_pl})


def page(client, path, lang="pl"):
    client.set_cookie("lang", lang)
    return client.get(path).get_data(as_text=True)


@pytest.fixture
def admin(sign_in):
    sign_in("admin")


# --- access -------------------------------------------------------------------------------

PROTECTED = [
    ("get", "/admin/areas"),
    ("post", "/admin/areas"),
    ("get", "/admin/seniority-levels"),
    ("get", "/admin/seniority-levels/1/edit"),
    ("post", "/admin/seniority-levels/1/edit"),
    ("post", "/admin/seniority-levels/1/delete"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
@pytest.mark.parametrize("role", ["hr", "interviewer"])
def test_other_roles_get_403(client, sign_in, sql, method, path, role):
    sign_in(role)
    data = {"name_en": "X", "name_pl": "Y"} if method == "post" else None
    assert getattr(client, method)(path, data=data).status_code == 403
    assert sql("SELECT COUNT(*) FROM seniority_levels") == [(3,)]
    assert sql("SELECT COUNT(*) FROM areas") == [(0,)]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_signed_out_visitor_is_redirected_to_login(client, method, path):
    response = getattr(client, method)(path)
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"


def test_admin_home_links_to_both_lists(client, admin):
    html = page(client, "/admin")
    assert 'href="/admin/areas"' in html
    assert 'href="/admin/seniority-levels"' in html


def test_unknown_list_is_404(client, admin):
    assert client.get("/admin/nonsense").status_code == 404


# --- seeding and display ------------------------------------------------------------------


def test_seniority_levels_are_seeded_in_order_with_polish_names(client, admin):
    pl = page(client, "/admin/seniority-levels", "pl")
    assert pl.index("Starszy") < pl.index("Średni") < pl.index("Młodszy")
    en = page(client, "/admin/seniority-levels", "en")
    assert en.index("Senior") < en.index("Regular") < en.index("Junior")


def test_areas_start_empty(client, admin):
    assert "Nie zdefiniowano jeszcze żadnych obszarów." in page(client, "/admin/areas", "pl")
    assert "No areas defined yet." in page(client, "/admin/areas", "en")


def test_deleted_seniority_levels_are_not_reseeded_on_restart(app, client, admin, sql):
    for (level_id,) in sql("SELECT id FROM seniority_levels"):
        client.post(f"/admin/seniority-levels/{level_id}/delete")
    assert sql("SELECT COUNT(*) FROM seniority_levels") == [(0,)]
    create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": app.config["DATABASE"]})
    assert sql("SELECT COUNT(*) FROM seniority_levels") == [(0,)]


def test_list_shows_name_in_active_language(client, admin):
    create(client, "areas", "Java development", "Programowanie w Javie")
    pl = page(client, "/admin/areas", "pl")
    assert "Programowanie w Javie" in pl and "Java development" not in pl
    en = page(client, "/admin/areas", "en")
    assert "Java development" in en and "Programowanie w Javie" not in en


def test_areas_are_listed_alphabetically_in_active_language(client, admin):
    create(client, "areas", "Zeta", "Alfa")
    create(client, "areas", "Alpha", "Zulu")
    en = page(client, "/admin/areas", "en")
    assert en.index("Alpha") < en.index("Zeta")
    pl = page(client, "/admin/areas", "pl")
    assert pl.index("Alfa") < pl.index("Zulu")


# --- create -------------------------------------------------------------------------------


@pytest.mark.parametrize(("slug", "table"), KINDS)
def test_create_item_with_both_names(client, admin, sql, slug, table):
    response = create(client, slug, "Business Analyst", "Analityk biznesowy")
    assert response.status_code == 302
    assert response.headers["Location"] == f"/admin/{slug}"
    rows = sql(f"SELECT name_en, name_pl FROM {table} WHERE name_en = 'Business Analyst'")
    assert rows == [("Business Analyst", "Analityk biznesowy")]


def test_new_seniority_level_is_appended_last(client, admin):
    create(client, "seniority-levels", "Lead", "Główny")
    en = page(client, "/admin/seniority-levels", "en")
    assert en.index("Junior") < en.index("Lead")


@pytest.mark.parametrize(
    ("slug", "message_en", "message_pl"),
    [
        ("areas", "Area added.", "Dodano obszar."),
        ("seniority-levels", "Seniority level added.", "Dodano poziom doświadczenia."),
    ],
)
def test_success_message_is_shown_in_active_language(client, admin, slug, message_en, message_pl):
    client.set_cookie("lang", "pl")
    create(client, slug, "Thing", "Rzecz")
    assert message_pl in client.get(f"/admin/{slug}").get_data(as_text=True)
    client.set_cookie("lang", "en")
    create(client, slug, "Thing 2", "Rzecz 2")
    assert message_en in client.get(f"/admin/{slug}").get_data(as_text=True)


@pytest.mark.parametrize("slug", KIND_SLUGS)
def test_names_are_trimmed(client, admin, sql, slug):
    table = dict(KINDS)[slug]
    create(client, slug, "  Padded  ", "\tUzupełniony ")
    assert sql(f"SELECT name_en, name_pl FROM {table} WHERE name_en = 'Padded'") == [
        ("Padded", "Uzupełniony")
    ]


@pytest.mark.parametrize("slug", KIND_SLUGS)
@pytest.mark.parametrize(
    ("name_en", "name_pl", "expected_error"),
    [
        ("", "Coś", "English name is required."),
        ("Something", "", "Polish name is required."),
        ("   ", "Coś", "English name is required."),
        ("Something", "   ", "Polish name is required."),
    ],
)
def test_both_names_are_required(client, admin, sql, slug, name_en, name_pl, expected_error):
    table = dict(KINDS)[slug]
    before = sql(f"SELECT COUNT(*) FROM {table}")
    response = create(client, slug, name_en, name_pl)
    assert response.status_code == 400
    client.set_cookie("lang", "en")
    html = create(client, slug, name_en, name_pl).get_data(as_text=True)
    assert expected_error in html
    assert sql(f"SELECT COUNT(*) FROM {table}") == before


def test_name_length_is_limited(client, admin, sql):
    client.set_cookie("lang", "en")
    html = create(client, "areas", "x" * 101, "ok").get_data(as_text=True)
    assert "Name must be at most 100 characters." in html
    assert sql("SELECT COUNT(*) FROM areas") == [(0,)]
    assert create(client, "areas", "x" * 100, "ok").status_code == 302


def test_form_keeps_entered_values_after_an_error(client, admin):
    html = create(client, "areas", "Typed", "").get_data(as_text=True)
    assert 'value="Typed"' in html


def test_html_in_names_is_escaped(client, admin):
    create(client, "areas", "<script>alert(1)</script>", "<b>pogrubiony</b>")
    for lang in ("pl", "en"):
        html = page(client, "/admin/areas", lang)
        assert "<script>alert(1)</script>" not in html
        assert "<b>pogrubiony</b>" not in html
    assert "&lt;script&gt;" in page(client, "/admin/areas", "en")


# --- duplicates ---------------------------------------------------------------------------


@pytest.mark.parametrize("slug", KIND_SLUGS)
def test_duplicate_english_name_is_rejected_ignoring_case(client, admin, sql, slug):
    table = dict(KINDS)[slug]
    create(client, slug, "Unique", "Unikalny")
    client.set_cookie("lang", "en")
    response = create(client, slug, "UNIQUE", "Inny")
    assert response.status_code == 400
    assert "This English name already exists." in response.get_data(as_text=True)
    assert sql(f"SELECT COUNT(*) FROM {table} WHERE name_pl = 'Inny'") == [(0,)]


@pytest.mark.parametrize("slug", KIND_SLUGS)
def test_duplicate_polish_name_is_rejected_ignoring_case_and_diacritics_case(
    client, admin, sql, slug
):
    table = dict(KINDS)[slug]
    create(client, slug, "Unique", "Środkowy")
    client.set_cookie("lang", "en")
    response = create(client, slug, "Other", "ŚRODKOWY")
    assert response.status_code == 400
    assert "This Polish name already exists." in response.get_data(as_text=True)
    assert sql(f"SELECT COUNT(*) FROM {table} WHERE name_en = 'Other'") == [(0,)]


def test_duplicate_of_seeded_seniority_level_is_rejected(client, admin):
    assert create(client, "seniority-levels", "senior", "Nowy").status_code == 400
    assert create(client, "seniority-levels", "Nowy", "średni").status_code == 400


def test_same_text_in_both_languages_of_one_item_is_allowed(client, admin):
    assert create(client, "areas", "HR", "HR").status_code == 302


def test_a_name_may_repeat_across_different_languages_of_different_items(client, admin):
    create(client, "areas", "Alpha", "Beta")
    assert create(client, "areas", "Beta", "Gamma").status_code == 302


def test_same_names_are_allowed_in_the_two_different_lists(client, admin):
    create(client, "areas", "Senior", "Starszy")
    assert create(client, "areas", "Other", "Inny").status_code == 302


# --- edit ---------------------------------------------------------------------------------


def make_area(client, sql, name_en="Java development", name_pl="Programowanie w Javie"):
    create(client, "areas", name_en, name_pl)
    return sql("SELECT id FROM areas WHERE name_en = ?", (name_en,))[0][0]


def test_edit_form_shows_both_names(client, admin, sql):
    area_id = make_area(client, sql)
    html = page(client, f"/admin/areas/{area_id}/edit", "pl")
    assert 'value="Java development"' in html
    assert 'value="Programowanie w Javie"' in html


@pytest.mark.parametrize("lang", ["pl", "en"])
def test_rename_item(client, admin, sql, lang):
    area_id = make_area(client, sql)
    client.set_cookie("lang", lang)
    response = client.post(
        f"/admin/areas/{area_id}/edit", data={"name_en": "Java dev", "name_pl": "Java deweloper"}
    )
    assert response.status_code == 302
    assert sql("SELECT name_en, name_pl FROM areas WHERE id = ?", (area_id,)) == [
        ("Java dev", "Java deweloper")
    ]


def test_rename_seniority_level_keeps_its_position(client, admin, sql):
    client.post("/admin/seniority-levels/2/edit", data={"name_en": "Mid", "name_pl": "Pośredni"})
    en = page(client, "/admin/seniority-levels", "en")
    assert en.index("Senior") < en.index("Mid") < en.index("Junior")


def test_saving_without_changing_the_names_is_allowed(client, admin, sql):
    area_id = make_area(client, sql)
    response = client.post(
        f"/admin/areas/{area_id}/edit",
        data={"name_en": "Java development", "name_pl": "Programowanie w Javie"},
    )
    assert response.status_code == 302


def test_changing_only_the_case_of_own_name_is_allowed(client, admin, sql):
    area_id = make_area(client, sql)
    response = client.post(
        f"/admin/areas/{area_id}/edit",
        data={"name_en": "JAVA DEVELOPMENT", "name_pl": "Programowanie w Javie"},
    )
    assert response.status_code == 302


def test_rename_to_a_name_of_another_item_is_rejected(client, admin, sql):
    make_area(client, sql)
    other = make_area(client, sql, "Testing", "Testowanie")
    client.set_cookie("lang", "en")
    response = client.post(
        f"/admin/areas/{other}/edit",
        data={"name_en": "java development", "name_pl": "Testowanie"},
    )
    assert response.status_code == 400
    assert "This English name already exists." in response.get_data(as_text=True)
    assert sql("SELECT name_en FROM areas WHERE id = ?", (other,)) == [("Testing",)]


def test_rename_requires_both_names(client, admin, sql):
    area_id = make_area(client, sql)
    response = client.post(f"/admin/areas/{area_id}/edit", data={"name_en": "", "name_pl": "X"})
    assert response.status_code == 400
    assert sql("SELECT name_en FROM areas WHERE id = ?", (area_id,)) == [("Java development",)]


@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize("item_id", ["999", "abc"])
def test_edit_of_unknown_item_is_404(client, admin, method, item_id):
    data = {"name_en": "A", "name_pl": "B"} if method == "post" else None
    assert getattr(client, method)(f"/admin/areas/{item_id}/edit", data=data).status_code == 404


# --- delete -------------------------------------------------------------------------------


@pytest.mark.parametrize(("slug", "table"), KINDS)
def test_delete_unused_item(client, admin, sql, slug, table):
    create(client, slug, "Temporary", "Tymczasowy")
    item_id = sql(f"SELECT id FROM {table} WHERE name_en = 'Temporary'")[0][0]
    response = client.post(f"/admin/{slug}/{item_id}/delete")
    assert response.status_code == 302
    assert sql(f"SELECT COUNT(*) FROM {table} WHERE id = ?", (item_id,)) == [(0,)]


def test_delete_requires_post(client, admin, sql):
    area_id = make_area(client, sql)
    assert client.get(f"/admin/areas/{area_id}/delete").status_code == 405
    assert sql("SELECT COUNT(*) FROM areas") == [(1,)]


def test_delete_unknown_item_is_404(client, admin):
    assert client.post("/admin/areas/999/delete").status_code == 404


@pytest.mark.parametrize(
    ("slug", "table", "lang", "expected"),
    [
        ("areas", "areas", "en", "This area is in use and cannot be deleted."),
        ("areas", "areas", "pl", "Ten obszar jest używany i nie można go usunąć."),
        (
            "seniority-levels",
            "seniority_levels",
            "en",
            "This seniority level is in use and cannot be deleted.",
        ),
        (
            "seniority-levels",
            "seniority_levels",
            "pl",
            "Ten poziom doświadczenia jest używany i nie można go usunąć.",
        ),
    ],
)
def test_item_in_use_cannot_be_deleted(client, admin, sql, slug, table, lang, expected):
    # Simulates a later table (qualification, interview) with a foreign key to the item.
    create(client, slug, "Busy", "Zajęty")
    item_id = sql(f"SELECT id FROM {table} WHERE name_en = 'Busy'")[0][0]
    sql(f"CREATE TABLE reference (item_id INTEGER NOT NULL REFERENCES {table}(id))")
    sql("INSERT INTO reference (item_id) VALUES (?)", (item_id,))
    client.set_cookie("lang", lang)
    response = client.post(f"/admin/{slug}/{item_id}/delete", follow_redirects=True)
    html = response.get_data(as_text=True)
    assert expected in html
    assert 'role="alert"' in html
    assert sql(f"SELECT COUNT(*) FROM {table} WHERE id = ?", (item_id,)) == [(1,)]
    # Once nothing refers to it any more, it can be deleted.
    sql("DELETE FROM reference")
    client.post(f"/admin/{slug}/{item_id}/delete")
    assert sql(f"SELECT COUNT(*) FROM {table} WHERE id = ?", (item_id,)) == [(0,)]
