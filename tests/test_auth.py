import sqlite3

import pytest
from flask import session

HOMES = {"admin": "/admin", "interviewer": "/interviewer", "hr": "/hr"}


# --- signed out ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/", "/admin", "/interviewer", "/hr"])
def test_signed_out_visitor_is_redirected_to_login(client, path):
    response = client.get(path)
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"


def test_login_page_lists_all_users_with_roles(client, make_user):
    make_user("Ewa Interviewer", "interviewer")
    make_user("Jan HR", "hr")
    html = client.get("/login").get_data(as_text=True)
    for name, role, label in [
        ("Admin", "admin", "Administrator"),
        ("Ewa Interviewer", "interviewer", "Prowadzący rozmowę"),
        ("Jan HR", "hr", "Przedstawiciel HR"),
    ]:
        assert f'<span class="user-card-name">{name}</span>' in html
        assert f'<span class="badge badge-{role}">{label}</span>' in html


def test_login_page_has_language_switcher_and_works_signed_out(client):
    html = client.get("/login").get_data(as_text=True)
    assert "/lang/en?next=/login" in html
    # The switcher link must be usable without being signed in.
    response = client.get("/lang/en?next=/login")
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"


def test_login_page_shows_user_roles_in_english(client):
    client.get("/lang/en")
    html = client.get("/login").get_data(as_text=True)
    assert '<span class="badge badge-admin">Admin</span>' in html


# --- signing in ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["admin", "interviewer", "hr"])
def test_sign_in_redirects_to_role_home(client, make_user, role):
    user_id = 1 if role == "admin" else make_user(f"User {role}", role)
    response = client.post("/login", data={"user_id": user_id})
    assert response.status_code == 302
    assert response.headers["Location"] == HOMES[role]


@pytest.mark.parametrize("role", ["admin", "interviewer", "hr"])
def test_role_home_shows_name_role_and_navigation_area(client, sign_in, role):
    sign_in(role)
    response = client.get(HOMES[role])
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'id="role-nav"' in html
    name = "Admin" if role == "admin" else f"Test {role}"
    assert f"Zalogowano jako {name}" in html


def test_root_redirects_signed_in_user_to_role_home(client, sign_in):
    sign_in("hr")
    assert client.get("/").headers["Location"] == "/hr"


def test_unknown_user_id_does_not_sign_in(client):
    response = client.post("/login", data={"user_id": 999})
    assert response.headers["Location"] == "/login"
    assert client.get("/admin").headers["Location"] == "/login"


def test_missing_or_invalid_user_id_does_not_sign_in(client):
    for data in ({}, {"user_id": "abc"}):
        assert client.post("/login", data=data).headers["Location"] == "/login"
    assert client.get("/admin").headers["Location"] == "/login"


def test_login_is_post_only_for_signing_in(client):
    # A plain GET with a user id must not sign anyone in.
    client.get("/login?user_id=1")
    assert client.get("/admin").headers["Location"] == "/login"


# --- role access --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "forbidden_path"),
    [
        ("interviewer", "/admin"),
        ("hr", "/admin"),
        ("admin", "/hr"),
        ("hr", "/interviewer"),
        ("interviewer", "/hr"),
        ("admin", "/interviewer"),
    ],
)
def test_wrong_role_gets_403(client, sign_in, role, forbidden_path):
    sign_in(role)
    assert client.get(forbidden_path).status_code == 403


def test_403_page_is_translated(client, sign_in):
    sign_in("hr")
    assert "Brak dostępu" in client.get("/admin").get_data(as_text=True)
    client.get("/lang/en")
    assert "Access denied" in client.get("/admin").get_data(as_text=True)


# --- logout -------------------------------------------------------------------------------


def test_logout_button_shown_on_every_signed_in_page(client, sign_in):
    sign_in("admin")
    for path in ("/admin", "/hr"):  # a normal page and the 403 page
        assert 'action="/logout"' in client.get(path).get_data(as_text=True)


def test_logout_button_not_shown_when_signed_out(client):
    assert 'action="/logout"' not in client.get("/login").get_data(as_text=True)


def test_logout_clears_selection_and_redirects_to_login(client, sign_in):
    sign_in("admin")
    response = client.post("/logout")
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"
    assert client.get("/admin").headers["Location"] == "/login"
    html = client.get("/login").get_data(as_text=True)
    assert 'action="/logout"' not in html


def test_logout_requires_post(client, sign_in):
    sign_in("admin")
    assert client.get("/logout").status_code == 405
    assert client.get("/admin").status_code == 200  # still signed in


def test_logout_keeps_language_choice(client, sign_in):
    sign_in("admin")
    client.get("/lang/en")
    client.post("/logout")
    assert '<html lang="en">' in client.get("/login").get_data(as_text=True)


# --- session integrity --------------------------------------------------------------------


def test_session_only_holds_user_id(client, sign_in):
    user_id = sign_in("admin")
    with client.session_transaction() as sess:
        assert dict(sess) == {"user_id": user_id}


def test_tampered_session_cookie_is_ignored(client, sign_in):
    sign_in("admin")
    cookie = client.get_cookie("session")
    client.set_cookie("session", cookie.value[:-3] + "xyz")
    assert client.get("/admin").headers["Location"] == "/login"


def test_unsigned_forged_session_cookie_is_ignored(client):
    client.set_cookie("session", '{"user_id": 1}')
    assert client.get("/admin").headers["Location"] == "/login"


def test_session_for_deleted_user_is_cleared(app, client, sign_in):
    sign_in("hr")
    con = sqlite3.connect(app.config["DATABASE"])
    con.execute("DELETE FROM users WHERE role = 'hr'")
    con.commit()
    con.close()
    assert client.get("/hr").headers["Location"] == "/login"
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_session_cookie_flags(client, sign_in):
    client.post("/login", data={"user_id": 1})
    cookie = client.get_cookie("session")
    assert cookie.http_only
    assert cookie.same_site == "Lax"


def test_switching_user_replaces_previous_session(client, sign_in, make_user):
    sign_in("admin")
    hr_id = make_user("Other HR", "hr")
    client.post("/login", data={"user_id": hr_id})
    assert client.get("/admin").status_code == 403
    assert client.get("/hr").status_code == 200


def test_current_user_is_available_in_request_context(app, client, sign_in):
    user_id = sign_in("admin")
    with client:
        client.get("/admin")
        assert session["user_id"] == user_id


def test_stylesheet_is_served_without_signing_in(client):
    response = client.get("/static/style.css")
    assert response.status_code == 200
    assert response.mimetype == "text/css"
    assert b"--brand: #d10077" in response.data
