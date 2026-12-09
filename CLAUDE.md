# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

The repository has no code yet. This is a prototype of a browser-based application for managing an HR interview process. Update this file as soon as the project is scaffolded (run/lint/test commands, real structure).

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

## Development process (SDLC)

Work follows the SDLC plugin (https://github.com/andrew-git-account/sdlc-plugin), installed as the `sdlc:*` skills:

- `/sdlc:create-requirement` — add a backlog requirement (an `SP` file)
- `/sdlc:verify-requirement <SP number>` — check that a requirement is sound, testable and implementable
- `/sdlc:list [active|done|all]` — list stories and their status
- `/sdlc:done <SP number>` — close a story after it is implemented and tested (status `In Testing`). It moves the file to `backlog/done/` and commits and pushes.

**Last SP number: 006**

Implement against a backlog requirement rather than ad hoc, and drive status changes through these skills rather than editing backlog files by hand.

## Commands

None yet. Add the run, lint, test and single-test commands here once the project is scaffolded.
