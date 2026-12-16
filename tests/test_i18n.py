from datetime import UTC, datetime
from gettext import GNUTranslations
from pathlib import Path

import pytest
from babel.messages.extract import extract_from_dir
from babel.messages.pofile import read_po

from app.i18n import date_local, datetime_local

APP_DIR = Path(__file__).resolve().parent.parent / "app"
# (path, role to sign in as or None). Add every new page here so it is checked in both languages.
PAGES = [
    ("/login", None),
    ("/admin", "admin"),
    ("/interviewer", "interviewer"),
    ("/hr", "hr"),
    ("/admin", "hr"),  # the 403 page
    ("/admin/users", "admin"),
    ("/admin/users/1/edit", "admin"),
    ("/admin/areas", "admin"),
    ("/admin/seniority-levels", "admin"),
    ("/admin/seniority-levels/1/edit", "admin"),
    ("/hr/candidates/new", "hr"),
    ("/hr/candidates/1/arrange", "hr"),
    ("/hr/candidates/1/cancel", "hr"),
    ("/hr/candidates/3/form", "hr"),
    ("/interviewer/interviews/2/conduct", "interviewer"),
    ("/interviewer/interviews/3/form", "interviewer"),
    ("/hr/candidates/1/arrange?duration=45", "hr"),  # inline validation error
    ("/hr?status=planned", "hr"),
    ("/hr?status=bogus", "hr"),  # inline validation error
    ("/interviews", "hr"),
    ("/interviews", "admin"),
    ("/interviews?date_from=bad", "hr"),  # inline validation error
    ("/interviews", "interviewer"),  # the 403 page
]


def _catalog(lang):
    with open(APP_DIR / "translations" / lang / "LC_MESSAGES" / "messages.po", "rb") as f:
        return read_po(f)


def _source_message_ids():
    method_map = [("**.py", "python"), ("templates/**.html", "jinja2")]
    options_map = {"templates/**.html": {"extensions": "jinja2.ext.i18n"}}
    found = extract_from_dir(str(APP_DIR), method_map=method_map, options_map=options_map)
    return {message for _file, _line, message, _comments, _ctx in found}


# --- language selection -------------------------------------------------------------------


def test_default_language_is_polish(client):
    response = client.get("/login")
    assert '<html lang="pl">'.encode() in response.data
    assert "Menedżer rozmów rekrutacyjnych".encode() in response.data


def test_default_ignores_accept_language(client):
    response = client.get("/login", headers={"Accept-Language": "en-US,en;q=0.9"})
    assert b'<html lang="pl">' in response.data


def test_switcher_present_and_marks_active_language(client):
    html = client.get("/login").get_data(as_text=True)
    assert "/lang/en?next=/login" in html
    assert '<strong aria-current="true">PL</strong>' in html


def test_switching_sets_cookie_and_redirects_back(client):
    response = client.get("/lang/en?next=/")
    assert response.status_code == 302
    assert response.headers["Location"] == "/"
    cookie = response.headers["Set-Cookie"]
    assert "lang=en" in cookie
    assert "Max-Age=31536000" in cookie  # persists after the browser is closed
    assert "SameSite=Lax" in cookie


def test_choice_persists_on_later_requests(client):
    client.get("/lang/en")
    html = client.get("/login").get_data(as_text=True)
    assert '<html lang="en">' in html
    assert "Interview Manager" in html
    client.get("/lang/pl")
    assert '<html lang="pl">' in client.get("/login").get_data(as_text=True)


def test_unknown_language_is_rejected(client):
    assert client.get("/lang/de").status_code == 404


@pytest.mark.parametrize("target", ["https://evil.example/", "//evil.example/", "/\\evil.example"])
def test_unsafe_next_is_replaced_with_root(client, target):
    response = client.get("/lang/en", query_string={"next": target})
    assert response.headers["Location"] == "/"


def test_invalid_cookie_falls_back_to_polish(client):
    client.set_cookie("lang", "xx")
    assert b'<html lang="pl">' in client.get("/login").data


# --- date and time formatting -------------------------------------------------------------


@pytest.mark.parametrize(
    ("lang", "moment", "expected_datetime", "expected_date"),
    [
        ("pl", datetime(2026, 12, 10, 13, 30, tzinfo=UTC), "10.12.2026 14:30", "10.12.2026"),
        # Summer time: Warsaw is UTC+2
        ("pl", datetime(2026, 7, 1, 12, 0, tzinfo=UTC), "01.07.2026 14:00", "01.07.2026"),
        ("en", datetime(2026, 12, 10, 13, 30, tzinfo=UTC), "Dec 10, 2026 2:30 PM", "Dec 10, 2026"),
        # Naive datetimes are taken as UTC
        ("pl", datetime(2026, 12, 10, 13, 30), "10.12.2026 14:30", "10.12.2026"),
    ],
)
def test_date_and_time_formatting(app, lang, moment, expected_datetime, expected_date):
    with app.test_request_context("/", headers={"Cookie": f"lang={lang}"}):
        assert datetime_local(moment).replace(" ", " ") == expected_datetime
        assert date_local(moment) == expected_date


def test_formatting_uses_configured_time_zone(app):
    app.config["TIMEZONE"] = "UTC"
    with app.test_request_context("/"):
        assert datetime_local(datetime(2026, 12, 10, 13, 30, tzinfo=UTC)) == "10.12.2026 13:30"


# --- translation completeness -------------------------------------------------------------


@pytest.mark.parametrize("lang", ["pl", "en"])
@pytest.mark.parametrize(("path", "role"), PAGES)
def test_every_page_renders_in_both_languages(client, sign_in, sql, path, role, lang):
    # One new candidate (id 1), so that the arrange page has something to show.
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Seeded area', 'Obszar z danych')")
    sql(
        "INSERT INTO interviews (candidate_name, area_id, seniority_id, status, created_by_id,"
        " created_at) VALUES ('Seeded', 1, 1, 'new', 1, '2026-12-01T08:00:00Z')"
    )
    # An interviewer with a planned interview that has started (id 2) and a done one with answers
    # (id 3), for the conduct and filled-form pages.
    sql("INSERT INTO users (name, role) VALUES ('Seeded interviewer', 'interviewer')")
    for status in ("planned", "done"):
        sql(
            "INSERT INTO interviews (candidate_name, area_id, seniority_id, status, created_by_id,"
            " created_at, interviewer_id, booked_by_id, start_utc, end_utc)"
            " VALUES ('Seeded', 1, 1, ?, 1, '2026-12-01T08:00:00Z', 2, 1,"
            " '2020-01-01T09:00:00Z', '2020-01-01T10:00:00Z')",
            (status,),
        )
    sql(
        "INSERT INTO interview_answers (interview_id, entry_id, rating, comment)"
        " VALUES (3, 1, 4, 'x')"
    )
    if role:
        sign_in(role)
    client.set_cookie("lang", lang)
    response = client.get(path)
    assert response.status_code in (200, 400, 403)
    assert f'<html lang="{lang}">'.encode() in response.data


@pytest.mark.parametrize("lang", ["pl", "en"])
@pytest.mark.parametrize("error", [False, True])
def test_site_password_page_renders_in_both_languages(app, lang, error):
    app.config["SITE_PASSWORD"] = "secret"
    client = app.test_client()
    client.set_cookie("lang", lang)
    if error:
        response = client.post("/site-password", data={"password": "bad"})
        assert response.status_code == 401
    else:
        response = client.get("/site-password")
        assert response.status_code == 200
    assert f'<html lang="{lang}">'.encode() in response.data


@pytest.mark.parametrize("lang", ["pl", "en"])
def test_catalog_covers_every_source_string_and_has_no_empty_translation(lang):
    catalog = _catalog(lang)
    translated = {m.id: m.string for m in catalog if m.id}
    missing = _source_message_ids() - translated.keys()
    assert not missing, f"not in the {lang} catalog (run extract + update): {sorted(missing)}"
    empty = [msgid for msgid, text in translated.items() if not text]
    assert not empty, f"empty translations in {lang}: {empty}"


def test_polish_strings_are_actually_translated():
    same = [m.id for m in _catalog("pl") if m.id and m.string == m.id]
    assert not same, f"Polish text identical to English source: {same}"


@pytest.mark.parametrize("lang", ["pl", "en"])
def test_compiled_catalog_matches_po_file(lang):
    mo_path = APP_DIR / "translations" / lang / "LC_MESSAGES" / "messages.mo"
    assert mo_path.exists(), f"{mo_path} missing (run compile)"
    with open(mo_path, "rb") as f:
        compiled = GNUTranslations(f)
    stale = [m.id for m in _catalog(lang) if m.id and compiled.gettext(m.id) != m.string]
    assert not stale, f"{lang} .mo is out of date with the .po (run compile): {stale}"
