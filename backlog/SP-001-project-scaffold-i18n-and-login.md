# SP-001: Project scaffold, i18n and user-picker login

**Priority**: High
**Status**: Open

## Description
Set up the Flask + SQLite application skeleton with Polish/English support and a login page where a user is picked from a list. This is the foundation for all other stories.

## Acceptance Criteria
- [ ] The app starts with a single documented command and serves pages in the browser; run, lint and single-test commands are documented in CLAUDE.md.
- [ ] The database is created on first start and seeded with one admin user.
- [ ] An unauthorized visitor to any page is redirected to the login page, which lists all users (name and role); selecting one signs the visitor in and opens the home page for that role (admin, interviewer, hr).
- [ ] A Logout button clears the selection and redirects to the login page.
- [ ] Pages for a role are not accessible to other roles (e.g. an interviewer opening an admin URL is refused).
- [ ] UI languages are Polish (default) and English; an EN | PL switcher is visible on every page including login, and the choice persists across pages in the session.
- [ ] All UI text goes through Flask-Babel; both catalogs are complete and no hard-coded strings exist in templates or JS.
- [ ] Dates and times are formatted according to the active language; all times use one configured time zone.

## Notes / Context
No real authentication in v1 (demo-style user picker). Stack: Flask, Jinja, SQLite, Flask-Babel. Every later story must also be fully available in EN and PL.

## Implementation Notes
_Filled in when the work is done, before moving to backlog/done/._
