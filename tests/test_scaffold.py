import sqlite3

from app import create_app


def test_base_layout_is_rendered(client):
    response = client.get("/login")
    assert response.status_code == 200
    assert b"<header" in response.data
    assert b"/static/style.css" in response.data
    assert "Menedżer rozmów rekrutacyjnych".encode() in response.data


def test_first_start_seeds_single_admin(app):
    rows = (
        sqlite3.connect(app.config["DATABASE"]).execute("SELECT name, role FROM users").fetchall()
    )
    assert rows == [("Admin", "admin")]


def test_restart_does_not_duplicate_seed(app):
    create_app({"TESTING": True, "DATABASE": app.config["DATABASE"]})
    count = (
        sqlite3.connect(app.config["DATABASE"]).execute("SELECT COUNT(*) FROM users").fetchone()[0]
    )
    assert count == 1


def test_timezone_defaults_to_warsaw(app):
    assert app.config["TIMEZONE"] == "Europe/Warsaw"
