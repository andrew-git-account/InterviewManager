# SP-001: Project scaffold

**Priority**: High
**Status**: In Testing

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
_Filled in when the work is done, before moving to backlog/done/._
