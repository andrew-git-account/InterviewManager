# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

A prototype of a browser-based application for managing an HR interview process. The v1 scope is implemented (stories SP-001 to SP-012):

- admin: areas, seniority levels, users and interviewer qualifications
- interviewer: two-week availability calendar that also shows the interviews booked with them
- HR: free-slot search, booking, and the list of scheduled interviews (also readable by admin)
- Polish and English UI, user-picker login with role-based access

Cancel and reschedule are out of scope for v1. The history of what was built is in `backlog/done/`; open stories are in `backlog/`.

## Stack (decided)

Python, Flask with Jinja templates (server-rendered), SQLite, Flask-Babel for i18n, FullCalendar (JS) for the interviewer calendar. Small JSON endpoints back the calendar.

## Domain and decided behavior

Roles: **admin**, **interviewer**, **hr**. The interviewee is not a user; HR enters the candidate's name only.

- **Login:** no real authentication. An unauthorized visitor lands on a login page and picks a user from a list. Logout clears the selection and redirects to that page. Admin creates interviewer and HR users; one seeded admin.
- **Admin:** manages areas (e.g. Java development, Business Analyst) and seniority levels (Senior, Regular, Junior), and each interviewer's qualifications, each an (area, seniority) pair.
- **Interviewer:** two-week calendar. Creates availability windows by mouse drag, at any time of day (not only working hours), 30-minute steps, min 1 hour. Sees own windows plus booked interviews (candidate name). A window with a booked interview cannot be removed or shrunk over it; free parts can be changed.
- **HR:** enters candidate name, area, seniority and duration (30 min to 2 h, 30-min steps). Sees free slots only for interviewers whose qualifications match, as time plus interviewer, with start times on 30-minute steps inside availability windows. Picks one to book. Sees all scheduled interviews, filterable by date, area, interviewer.
- **v1 scope:** booking only. Cancel and reschedule are explicitly out of scope for now.
- **Time:** one fixed time zone for everything (per-user zones may come later).

## Internationalization (required from the start)

UI languages are Polish (default) and English, with an EN | PL switcher on every page including login. All UI text goes through gettext (Flask-Babel); no hard-coded strings in templates or JS. FullCalendar uses its locale support, and dates and times are formatted per locale. Areas and seniority levels store a name in both languages (English and Polish fields), and the UI shows the active one. Candidate and user names are data and are never translated. Every story's acceptance criteria include "all text available in EN and PL".

Adding a translated string: write it in English in code or templates (`{{ _("...") }}` in Jinja, `gettext` in Python), run the four catalog commands under Commands, and add the Polish text. Add every new page to `PAGES` in `tests/test_i18n.py`. The tests fail when a string is missing from a catalog, has an empty translation, is a Polish string identical to its English source, or the `.mo` is stale.

## Development process (SDLC)

Work follows the SDLC plugin (https://github.com/andrew-git-account/sdlc-plugin), installed as the `sdlc:*` skills:

- `/sdlc:create-requirement` — add a backlog requirement (an `SP` file)
- `/sdlc:verify-requirement <SP number>` — check that a requirement is sound, testable and implementable
- `/sdlc:list [active|done|all]` — list stories and their status
- `/sdlc:done <SP number>` — close a story after it is implemented and tested (status `In Testing`). It moves the file to `backlog/done/` and commits and pushes.

**Last SP number: 014**

**Rule: every change that modifies the application is made under a backlog story.** Modifying the application means changing code, templates, styles and static assets, translation catalogs, the database schema, dependencies, or runtime configuration (settings that change how the app runs, such as `app/config.py`; tool settings such as the ruff and pytest sections of `pyproject.toml` or `.claude/launch.json` do not count). Tests and documentation that describe a changed behavior belong to the story for that change. This applies to small fixes, refactors and visual tweaks too. No story is needed for edits to `CLAUDE.md`, for backlog files (the sdlc skills manage them), or for documentation that does not describe a changed behavior, such as a README. When no story covers a change that modifies the application, create one with `/sdlc:create-requirement` and verify it with `/sdlc:verify-requirement` first, then implement. Do not implement first and write the story afterwards. Drive status changes through the skills rather than editing backlog files by hand.

## Commands

Windows / PowerShell, run from the repo root.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt   # setup (runtime and dev deps)
.venv\Scripts\python -m flask --app app run --debug       # run at http://localhost:5000
.venv\Scripts\ruff check .                                # lint
.venv\Scripts\ruff format .                               # format
.venv\Scripts\python -m pytest                            # all tests
.venv\Scripts\python -m pytest tests/test_scaffold.py::test_timezone_defaults_to_warsaw  # single test
```

Translation catalogs (`pybabel` from the venv; catalogs live in `app/translations`):

```powershell
.venv\Scripts\pybabel extract -F babel.cfg -o app/translations/messages.pot .   # 1. re-extract strings
.venv\Scripts\pybabel update -N -i app/translations/messages.pot -d app/translations # 2. merge into pl and en .po (-N: no fuzzy guesses)
# 3. fill in empty msgstr in both app/translations/{pl,en}/LC_MESSAGES/messages.po (remove any "#, fuzzy" flags)
.venv\Scripts\pybabel compile -d app/translations                                # 4. compile .mo (committed)
```

## Architecture

- `app/__init__.py` holds the `create_app(test_config=None)` factory. Tests pass a temporary `DATABASE` path through `test_config`; never point tests at `instance/`.
- Database: plain `sqlite3` (no ORM), one connection per request via `app/db.py`. `app/schema.sql` is executed with `CREATE TABLE IF NOT EXISTS` on every start, so new tables go there. The seed (one user "Admin", role `admin`) runs only when `users` is empty. The real database is `instance/interviews.sqlite` (git-ignored).
- `app/config.py`: `TIMEZONE` (default `Europe/Warsaw`, override with env `INTERVIEW_TIMEZONE`) is the single time zone for the whole app. Python 3.13 on Windows needs the `tzdata` package for `zoneinfo`.
- i18n (`app/i18n.py`): Flask-Babel with a cookie-based locale selector (`lang` cookie, `pl` or `en`, default `pl`; `Accept-Language` is ignored). `/lang/<code>?next=` sets the cookie and redirects (only local paths are accepted). Dates go through the `datetime_local` / `date_local` Jinja filters, which convert to `TIMEZONE` and use a fixed pattern per locale; use them for every date or time shown. The `.mo` files are committed.
- Auth (`app/auth.py`): no passwords. `POST /login` stores only `user_id` in Flask's signed session cookie (`SameSite=Lax`); `POST /logout` clears it. Two `before_request` hooks load `g.user` (a session pointing at a deleted user is cleared) and redirect signed-out visitors to `/login`, except endpoints in `PUBLIC_ENDPOINTS` (login, `/lang/<code>`, static): add a new endpoint there only if it must be reachable signed out. Protect pages with `@role_required("admin")` (HTTP 403, translated page). Role home pages `/admin`, `/interviewer`, `/hr` extend `role_home.html`, whose `nav` block is where later stories add navigation. `SECRET_KEY` comes from the environment or a random key persisted in `instance/secret_key`.
- Admin lists (`app/admin.py`): areas and seniority levels are two instances of one generic handler set, described by the `KINDS` dict (URL slug, table, lazy labels). Each item stores `name_en` and `name_pl`; show it with the `localized_name` filter. Duplicates are checked in Python (trimmed, `casefold`, per language), because SQLite `NOCASE` is ASCII-only. Seniority levels are ordered by `sort_order` and seeded only when their table is first created (so deleted levels do not return).
- Referencing areas or seniority levels: any later table that points at them (interviewer qualifications, interviews) must declare a `FOREIGN KEY` to `areas(id)` / `seniority_levels(id)` with the default NO ACTION. The delete screens catch the resulting `IntegrityError` to refuse deleting an item in use and need no other change.
- Styling: one hand-written stylesheet, `app/static/style.css`, no build step and no external assets (no web fonts or CDNs). All colors are CSS variables at the top; the palette comes from primaris.eu (magenta `--brand: #d10077`, text `#212529`, grey lines) plus teal and blue for the interviewer and HR role colors. Use the existing classes (`card`, `btn` / `btn-outline` / `btn-danger` / `btn-sm`, `badge badge-<role>`, `field` / `field-error`, `table-wrap`, `tiles`, `flash flash-<category>`) instead of inline styles or new colors. Some tests assert on markup (language switcher `<strong aria-current>`, `action="/logout"`, badge and card spans on the login page), so update them together with the templates.
- Users (`app/users.py`, `/admin/users`): admin-only blueprint sharing the guard `auth.require_admin` with `admin.py`. `interviewer_qualifications(user_id, area_id, seniority_id)` is unique per triple; its user FK is `ON DELETE CASCADE`, the area and seniority FKs are NO ACTION. "User has windows or interviews" is detected by inspecting the schema for foreign keys to `users` in any table other than the qualifications (`_foreign_keys_to_users`), so the SP-004 (windows) and SP-011 (interviews) tables only need to declare `REFERENCES users(id)`: that alone blocks deleting the user (IntegrityError) and changing the role away from interviewer. Qualifications stay one row per pair but are shown and edited per area: `_grouped_qualifications` builds "Area (Level, Level)" (areas by name, levels in seniority-list order); the edit page has one form (area select + a checkbox per level) that `save_qualifications` applies as an exact set for that area, `?area=<id>` (the Edit button) preselects the area and ticks its levels, and a one-line `onchange` on the select reloads the form for another area (so the ticks match the database). Rules: no self-delete (this also keeps the last admin), the sole admin cannot change role, names unique ignoring case (Python `casefold` plus a NOCASE unique index).
- Availability (`app/availability.py`, SP-004): `availability_windows(user_id REFERENCES users(id), start_utc, end_utc)` holds UTC instants as `YYYY-MM-DDTHH:MM:SSZ` text. The calendar on `/interviewer` (vendored FullCalendar 6 in `app/static/vendor/fullcalendar`, page script `app/static/availability.js`) runs in FullCalendar's `UTC` mode but shows Warsaw wall-clock times: the JSON endpoints under `/interviewer/availability` (GET list, POST create, PUT move/resize, DELETE) send and accept wall-clock strings without an offset, and only `availability.py` converts to and from UTC (so DST stays on the server; a skipped wall-clock time is refused, length is real elapsed time). Every rule is enforced there (30-minute steps, min 1 h, one local day, not in the past, today to today+13, started windows are locked); the JS only gives early feedback. Overlapping or touching windows of one interviewer are merged inside a `BEGIN IMMEDIATE` transaction (a merge across midnight yields a window that cannot be moved or resized, only deleted). POST/PUT require `application/json`, which is the CSRF defence on top of `SameSite=Lax`. UI text reaches the JS through `data-*` attributes rendered by Jinja. `app/clock.py` `now()` is the only source of the current time: tests set `app.config["NOW"]` to a callable returning a fixed instant (later stories reuse it). Deleting demo users in the dev database requires deleting their windows first (the foreign key refuses otherwise).
- Slot search (`app/slots.py`, SP-005): the HR page `/hr` holds a GET form (`name`, `area`, `seniority`, `duration`; a request carrying `name` is a search, invalid input gives 400 with inline errors) and `slots.find_slots(db, area_id, seniority_id, minutes)` returns `Slot(start, end, interviewer_id, interviewer_name)` (aware UTC) sorted by start, then interviewer name (casefold). Only interviewers holding the exact (area, seniority) pair count. For each window the first start is the later of window start and `clock.now()`, rounded up to :00/:30 on the local wall clock, then every 30 minutes while the whole interview fits in the window and the start is before the day after today+13; a window shorter than the duration gives nothing. Show times with the `time_local` filter (`HH:mm` / `h:mm a`). Known and accepted: on the autumn clock-change day the repeated hour gives two rows that start at the same wall-clock time, and the one spanning the change reads e.g. "02:00 – 02:00". `find_slots` also hides booked times and booking re-uses it (see Booking); the Book button lives in the results partial `_slot_rows.html`.
- Booking (`app/interviews.py`, SP-011): `interviews(candidate_name, interviewer_id, booked_by_id, area_id, seniority_id, start_utc, end_utc)`, every reference with the default NO ACTION (the duration is `end_utc - start_utc`). `POST /hr/book` (HR only) takes the search fields plus `interviewer` and `start` (a UTC instant `...Z`, so the repeated autumn hour is unambiguous), then, inside `availability.transaction` (`BEGIN IMMEDIATE`), re-runs `slots.find_slots` and inserts only if the search returns that exact (interviewer, start); search and booking therefore share one set of rules. Bad form values redirect to the GET search, which shows the inline errors; a slot that is gone flashes "That time is no longer available" and redirects to the refreshed results; success flashes the confirmation (candidate, interviewer, date, time, duration) and redirects there too. `find_slots` leaves out times overlapping a booked interview of the same interviewer (touching is fine). Tests that need a stand-in table must not call it `interviews` or `availability_windows`.
- Interviews on the calendar (SP-012): `GET /interviewer/availability/interviews?start=&end=` (same interviewer-only guard as the window endpoints) lists the signed-in interviewer's own interviews overlapping the range, with area and level in the active language; `availability.js` loads it as a second FullCalendar event source (`interview` class, blue, `editable: false`, clicks ignored, content built from text nodes only because candidate names are data, never `innerHTML`). Protection lives in `availability._ensure_interviews_covered`, called after a move/resize/delete inside the same `BEGIN IMMEDIATE` transaction: the interviewer's windows are merged (touching counts as one) and every interview of theirs must lie completely inside one stretch, otherwise the change is rolled back with HTTP 400 naming the first uncovered interview. Creating a window only grows the union and needs no check. A move or resize re-inserts the window, so the answer carries a new id. With cancel out of scope, a stretch that holds an interview can never be removed.
- Interview list (SP-006): `GET /interviews` in `app/interviews.py` (HR and admin via `role_required("hr", "admin")`, read-only: no form posts, other methods give 405). Access is decided per view, not per blueprint: `POST /hr/book` stays `role_required("hr")`. Filters `date_from`, `date_to`, `area`, `interviewer` come from the query string and are validated in `parse_filters`; any error returns 400 with inline messages and no list (an unfiltered list would pass for a filtered one). The date range is on the interview's start date in the configured zone, both ends inclusive: it is converted to UTC instants as `start >= local midnight of from` and `start < local midnight of (to + 1 day)`, so the clock change and late evening starts are handled. Rows sort by start, then interviewer name (casefold), then id; a row gets class `past` when `end <= clock.now()`. `slots.exists` is shared for the area check.
- Strings that are module-level constants (e.g. role labels) must use `lazy_gettext` imported as `_`, so the extractor finds them and they translate per request.
- Routes live in blueprints (`app/routes.py`), templates extend `app/templates/base.html`.
