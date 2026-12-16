"""SP-026: with SITE_PASSWORD set, the whole site needs the shared password first."""

import re

import pytest

from app import create_app

PASSWORD = "correct horse"


@pytest.fixture
def gated(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "DATABASE": str(tmp_path / "gated.sqlite"),
            "SITE_PASSWORD": PASSWORD,
        }
    )
    return app


@pytest.fixture
def gclient(gated):
    return gated.test_client()


def unlock(client, password=PASSWORD, **data):
    return client.post("/site-password", data={"password": password, **data})


# --- no gate ------------------------------------------------------------------------------


def test_no_gate_when_unset(client):
    assert client.get("/login").status_code == 200
    response = client.get("/site-password")
    assert response.status_code == 302 and response.headers["Location"].endswith("/login")


def test_no_gate_when_empty(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "DATABASE": str(tmp_path / "e.sqlite"),
            "SITE_PASSWORD": "",
        }
    )
    assert app.test_client().get("/login").status_code == 200


# --- the gate -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/login",
        "/admin",
        "/hr",
        "/interviewer",
        "/interviews",
        "/interviewer/availability",
        "/interviewer/availability/interviews?start=a&end=b",
        "/admin/areas",
        "/nope",
    ],
)
def test_pages_redirect_to_the_password_page(gclient, path):
    response = gclient.get(path)
    assert response.status_code == 302
    location = response.headers["Location"]
    assert "/site-password" in location
    assert "Log in" not in response.get_data(as_text=True)


def test_post_without_access_is_refused_and_does_nothing(gclient, gated):
    response = gclient.post("/login", data={"user_id": 1})
    assert response.status_code == 302 and "/site-password" in response.headers["Location"]
    assert gclient.get("/admin").status_code == 302  # still not signed in nor unlocked


def test_the_redirect_keeps_the_page_asked_for(gclient):
    location = gclient.get("/interviews?area=2").headers["Location"]
    assert "next=" in location and "interviews" in location


def test_password_page_has_the_form_and_the_switcher(gclient):
    gclient.set_cookie("lang", "en")
    html = gclient.get("/site-password").get_data(as_text=True)
    assert 'type="password"' in html and 'name="password"' in html
    assert "Password required" in html
    assert 'href="/lang/pl' in html
    assert "Log in" not in html


def test_static_and_language_switch_are_reachable(gclient):
    assert gclient.get("/static/style.css").status_code == 200
    response = gclient.get("/lang/en?next=/site-password")
    assert response.status_code == 302 and response.headers["Location"] == "/site-password"


# --- entering the password ---------------------------------------------------------------


@pytest.mark.parametrize("wrong", ["", "wrong", PASSWORD.upper(), PASSWORD + " "])
def test_wrong_or_empty_password_gives_401_and_no_access(gclient, wrong):
    gclient.set_cookie("lang", "en")
    response = unlock(gclient, wrong)
    assert response.status_code == 401
    assert "Wrong password." in response.get_data(as_text=True)
    assert gclient.get("/login").status_code == 302


def test_missing_field_is_wrong(gclient):
    assert gclient.post("/site-password", data={}).status_code == 401


def test_wrong_password_message_in_polish(gclient):
    assert "Nieprawidłowe hasło." in unlock(gclient, "x").get_data(as_text=True)


def test_correct_password_opens_login_by_default(gclient):
    response = unlock(gclient)
    assert response.status_code == 302 and response.headers["Location"].endswith("/login")
    assert gclient.get("/login").status_code == 200


def test_correct_password_returns_to_the_page_asked_for(gclient):
    response = unlock(gclient, next="/interviews?area=2")
    assert response.headers["Location"].endswith("/interviews?area=2")


@pytest.mark.parametrize("target", ["https://evil.example/", "//evil.example/x", "/\\evil"])
def test_only_local_paths_are_accepted_as_target(gclient, target):
    response = unlock(gclient, next=target)
    assert response.status_code == 302
    assert response.headers["Location"] == "/"


def test_the_password_page_form_carries_the_target(gclient):
    html = gclient.get("/site-password?next=/hr").get_data(as_text=True)
    assert re.search(r'name="next" value="/hr"', html)


def test_unlocked_site_works_as_before(gclient, gated):
    unlock(gclient)
    assert "Admin" in gclient.get("/login").get_data(as_text=True)
    assert gclient.post("/login", data={"user_id": 1}).status_code == 302
    assert gclient.get("/admin").status_code == 200


def test_site_access_survives_login_and_logout(gclient):
    unlock(gclient)
    gclient.post("/login", data={"user_id": 1})
    response = gclient.post("/logout")
    assert response.status_code == 302 and response.headers["Location"].endswith("/login")
    assert gclient.get("/login").status_code == 200  # not sent back to the password page
    assert gclient.get("/admin").status_code == 302  # but signed out


def test_site_access_survives_a_session_of_a_deleted_user(gclient, gated):
    unlock(gclient)
    gclient.post("/login", data={"user_id": 1})
    import sqlite3

    con = sqlite3.connect(gated.config["DATABASE"])
    con.execute("DELETE FROM users")
    con.commit()
    con.close()
    assert gclient.get("/login").status_code == 200  # this request drops the stale user
    assert gclient.get("/login").status_code == 200  # and the next one still has site access


def test_changing_the_password_revokes_earlier_access(gclient, gated):
    unlock(gclient)
    assert gclient.get("/login").status_code == 200
    gated.config["SITE_PASSWORD"] = "another one"
    assert gclient.get("/login").status_code == 302
