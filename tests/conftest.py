import sqlite3

import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "DATABASE": str(tmp_path / "test.sqlite"),
            "SITE_PASSWORD": None,
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()


def _query(app, sql, params=()):
    con = sqlite3.connect(app.config["DATABASE"])
    try:
        rows = con.execute(sql, params).fetchall()
        con.commit()
        return rows
    finally:
        con.close()


@pytest.fixture
def make_user(app):
    """Insert a user directly into the database and return its id."""

    def _make_user(name, role):
        con = sqlite3.connect(app.config["DATABASE"])
        try:
            cur = con.execute("INSERT INTO users (name, role) VALUES (?, ?)", (name, role))
            con.commit()
            return cur.lastrowid
        finally:
            con.close()

    return _make_user


@pytest.fixture
def sign_in(app, client, make_user):
    """Sign the test client in as a user of the given role (created on demand)."""

    def _sign_in(role):
        rows = _query(app, "SELECT id FROM users WHERE role = ? ORDER BY id", (role,))
        user_id = rows[0][0] if rows else make_user(f"Test {role}", role)
        response = client.post("/login", data={"user_id": user_id})
        assert response.status_code == 302
        return user_id

    return _sign_in


@pytest.fixture
def sql(app):
    """Run a statement against the test database (foreign keys on) and return its rows."""

    def _sql(statement, params=()):
        con = sqlite3.connect(app.config["DATABASE"])
        con.execute("PRAGMA foreign_keys = ON")
        try:
            rows = con.execute(statement, params).fetchall()
            con.commit()
            return rows
        finally:
            con.close()

    return _sql
