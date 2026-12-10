# SP-004: Interviewer availability calendar

**Priority**: High
**Status**: Done

## Description
An interviewer sees a calendar for the next two weeks and marks, with the mouse, the time windows in which they can conduct interviews. This story covers creating, moving, resizing and deleting windows; showing booked interviews and protecting booked windows come later (SP-012).

## Acceptance Criteria
**Calendar page**
- [x] The interviewer home page (`/interviewer`) shows a FullCalendar time-grid calendar of the 24 hours of each day on a 30-minute grid, with day and month names in the active language and times in the configured time zone.
- [x] The calendar covers 14 days, from today to today plus 13 days, shown as two pages of 7 days; the previous and next buttons switch between the two pages, and days outside the range cannot be reached or edited.
- [x] FullCalendar is served from the application itself (a vendored copy in `app/static`), not from a CDN.

**Editing with the mouse**
- [x] Dragging across a time range on one day creates an availability window. A window is at least 1 hour long, starts and ends on a 30-minute step, stays within one day (00:00 to 24:00), does not start before the current time and lies inside the 14-day range.
- [x] A window can be moved to another time or day and resized by dragging its edges, under the same rules.
- [x] Clicking a window offers a Delete action that removes it.
- [x] Windows of the same interviewer that overlap or touch are merged into one window; the calendar then shows the merged window. This also applies when one of them has already started: the merged window keeps the earlier start.
- [x] A window that has already started cannot be moved, resized or deleted.
- [x] Every change is saved immediately and is still there after reloading the page. When the server refuses a change, the calendar returns to the previous state and shows the translated reason.

**Server side**
- [x] JSON endpoints list the windows of a date range and create, update (move or resize) and delete a window. They work only for the signed-in interviewer and only on their own windows: other roles get 403, a signed-out visitor is redirected to login, and a window id of another user gives 404.
- [x] The server checks every rule above itself (30-minute step, minimum length, one day, not in the past, inside the range, already started); a violation returns HTTP 400 with a translated message and nothing is saved.
- [x] Windows are stored as UTC instants and converted to the configured time zone for display and for the day boundaries; a test with a fixed "current time" covers a day with a daylight-saving change.
- [x] The windows table has a foreign key to `users(id)` (default NO ACTION), so the SP-003 rules apply: a user with windows cannot be deleted, and an interviewer with windows cannot be given another role. A test proves both with real windows.
- [x] All text is available in EN and PL.

## Notes / Context
Depends on SP-001, SP-007 and SP-008. This is the largest story; the JavaScript part is checked in the browser, the rules by automated tests of the endpoints. FullCalendar (MIT license) is downloaded once and committed under `app/static/vendor`; the download needs the project owner's approval when the story is implemented. The calendar is mouse-driven by design; no keyboard alternative in v1. Booked interviews on the calendar and the protection of booked windows are in SP-012, after booking exists (SP-011).

## Implementation Notes
Completed 2026-12-10.

- `app/availability.py`: availability windows stored as UTC instants; JSON endpoints (list, create, move/resize, delete) that accept and return Warsaw wall-clock times; 30-minute steps, minimum 1 hour, one local day, within today to today+13, started windows locked; overlapping or touching windows merged in a `BEGIN IMMEDIATE` transaction; POST/PUT require `application/json`.
- `app/clock.py`: single source of the current time (tests set a fixed `NOW`).
- `app/static/availability.js` and vendored FullCalendar 6.1.22 (`app/static/vendor/fullcalendar`): fortnight calendar with drag-to-create, move, resize and a delete dialog; `app/templates/interviewer.html`; styles.
- `app/schema.sql`: `availability_windows`.
- Tests: `tests/test_availability.py`; full suite 338 passing at the time.
