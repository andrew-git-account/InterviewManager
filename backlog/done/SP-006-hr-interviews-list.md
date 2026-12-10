# SP-006: List of scheduled interviews

**Priority**: Medium
**Status**: Done

## Description
HR representatives see a list of all scheduled interviews and can filter it. Admin can open the same list read-only.

## Acceptance Criteria
**List**
- [x] The page lists all interviews booked by any HR user, one row each, with candidate name, area, seniority level (in the active language), interviewer, date, start and end time, duration and the HR user who booked it; dates and times are formatted for the active language in the configured time zone.
- [x] Interviews are sorted by start time, earliest first. Interviews that have already ended get the CSS class `past` and are shown in a muted style.
- [x] When there are no interviews, or none match the filters, a clear message is shown.

**Filters**
- [x] The list can be filtered by date range, area and interviewer; the filters can be combined, are submitted with GET (so the filtered list can be reloaded), keep their values after submitting, and a Clear action removes them.
- [x] The date range refers to the interview's start date in the configured time zone; both the from and the to date are inclusive, and either can be left empty.
- [x] An invalid date, or a from date after the to date, shows an inline error and the unfiltered list is not shown as if it were filtered.
- [x] The area and interviewer filters list all areas and all users with the interviewer role.

**Access**
- [x] HR and admin can open the page; the page has no create, change or delete actions, so it is read-only for both. Interviewers get 403 and a signed-out visitor is redirected to login.
- [x] Automated tests cover the columns, the sort order, each filter and their combinations, inclusive date boundaries, the `past` class (with a fixed "current time"), the empty states, the validation errors and the access rules.
- [x] All text is available in EN and PL.

## Notes / Context
Depends on SP-011 (interviews exist). Cancel and reschedule are not part of this version.

## Implementation Notes
Completed 2026-12-10.

- `app/interviews.py`: read-only `GET /interviews` for HR and admin; filters `date_from`, `date_to` (inclusive, local start date), `area`, `interviewer` validated in `parse_filters`, invalid input gives 400 with inline errors and no list; rows sorted by start, then interviewer, then id; `past` class when the interview has ended. Booking access moved from a blueprint guard to a per-view `role_required("hr")`.
- `app/templates/interviews_list.html`, tiles in `hr.html` and `admin.html`, styles; `app/slots.py` `exists` made public.
- Polish and English catalogs updated; pages added to `tests/test_i18n.py`.
- Tests: `tests/test_interview_list.py` (71 cases); full suite 536 passing.
