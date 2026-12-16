"""SP-025: the location of the database file can be set with INTERVIEW_DATABASE."""

import os
import sqlite3

from app import create_app, database_path


def test_the_default_location_is_in_the_instance_folder(monkeypatch):
    monkeypatch.delenv("INTERVIEW_DATABASE", raising=False)
    assert database_path("/some/instance") == os.path.join("/some/instance", "interviews.sqlite")


def test_the_variable_sets_the_location_and_its_folder_is_created(monkeypatch, tmp_path):
    target = tmp_path / "missing" / "deeper" / "app.sqlite"
    monkeypatch.setenv("INTERVIEW_DATABASE", str(target))
    app = create_app({"TESTING": True, "SECRET_KEY": "test"})
    assert app.config["DATABASE"] == str(target)
    assert target.exists()
    con = sqlite3.connect(target)
    try:
        assert con.execute("SELECT name FROM users").fetchall() == [("Admin",)]
    finally:
        con.close()


def test_an_empty_variable_means_the_default(monkeypatch):
    monkeypatch.setenv("INTERVIEW_DATABASE", "")
    assert database_path("/some/instance") == os.path.join("/some/instance", "interviews.sqlite")


def test_the_variable_overrides_the_default(monkeypatch):
    monkeypatch.setenv("INTERVIEW_DATABASE", "/home/data/interviews.sqlite")
    assert database_path("/some/instance") == "/home/data/interviews.sqlite"


def test_test_config_wins_over_the_variable(monkeypatch, tmp_path):
    monkeypatch.setenv("INTERVIEW_DATABASE", str(tmp_path / "from_env.sqlite"))
    chosen = tmp_path / "from_test_config.sqlite"
    app = create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": str(chosen)})
    assert app.config["DATABASE"] == str(chosen)
    assert chosen.exists() and not (tmp_path / "from_env.sqlite").exists()
