# SP-001: Project scaffold

**Priority**: High
**Status**: Done

## Description
Set up the Flask + SQLite application skeleton with the project tooling, a database that is created and seeded on first start, and a base page layout. This is the foundation for all other stories.

## Acceptance Criteria
- [x] The app starts with a single documented command and serves a page at `http://localhost:<port>/` in the browser.
- [x] Dependencies are declared in one file (e.g. `requirements.txt`), and a fresh virtual environment can be set up from it with the documented commands.
- [x] CLAUDE.md documents the commands to run the app, run the linter, run all tests and run a single test.
- [x] At least one automated test exists and passes with the documented test command.
- [x] On first start the SQLite database is created and seeded with one admin user named "Admin"; later starts do not duplicate the seed.
- [x] The time zone is a single configuration value, defaulting to `Europe/Warsaw`.
- [x] A base Jinja layout (header, content area) is used by the pages.

## Notes / Context
Stack: Flask, Jinja, SQLite. The user picker and role access are in SP-008, and the i18n framework in SP-007.

## Implementation Notes
Completed 2026-12-10.

- `app/__init__.py`, `app/config.py`, `app/db.py`, `app/schema.sql`: Flask app factory, fixed time zone (`Europe/Warsaw`), plain sqlite3 with one connection per request, schema run at every start, seeded Admin.
- `app/routes.py`, `app/templates/base.html`: first blueprint and base layout.
- `pyproject.toml`, `requirements.txt`, `.gitignore`: ruff and pytest configuration, dependencies (Flask, Flask-Babel, tzdata), ignored instance data.
- Tests: `tests/test_scaffold.py`, `tests/conftest.py` (temporary database per test).
