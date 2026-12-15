# SP-016: HR candidate list by status

**Priority**: High
**Status**: Done

## Description
The HR home page `/hr` becomes the list of candidates (the interview records of SP-015) so that HR can see everyone in one place and filter by status: new, planned, done and cancelled. The list is read-only in this story; adding candidates, arranging interviews and the other status changes follow in later stories.

## Acceptance Criteria
- [x] `/hr` lists every interview record, one row each, with candidate name, area and seniority level (in the active language), status, and interviewer, date and start–end time when the record has a slot (empty otherwise); dates and times are formatted for the active language in the configured time zone.
- [x] Rows are ordered newest added first: by `created_at` descending, then by id descending.
- [x] Status tabs All, New, Planned, Done and Cancelled are shown, each with the number of records; the selected tab is chosen with the `status` query parameter (absent means All), is marked as current, and filters the list. An unknown `status` value is refused with HTTP 400.
- [x] When there are no records, or none in the selected status, a message says so, and the two cases read differently.
- [x] The status is shown with a translated label (New / Nowy, Planned / Zaplanowany, Done / Odbyty, Cancelled / Anulowany).
- [x] The existing free-slot search card stays on the page, below the list and unchanged, until SP-018 replaces it.
- [x] The page has no actions on the rows. Only HR can open it: admin and interviewers get 403 and a signed-out visitor is redirected to login. Candidate names are escaped.
- [x] All text is available in EN and PL, `/hr` with a status is added to `PAGES` in `tests/test_i18n.py`, tests cover the columns, the order, the counts, each tab, the empty states, the invalid status and the access rules (with a fixed clock), CLAUDE.md describes the HR page, and ruff and the whole test suite pass.

## Notes / Context
Depends on SP-015. The Done and Cancelled tabs stay empty until the stories that set those statuses exist; this is intended. Admin does not see candidates at this stage; the scheduled-interviews page (SP-006) stays as it is.

## Implementation Notes
Completed 2026-12-16.

- `app/candidate_list.py` (new): `status_counts` and `list_candidates` (newest first, LEFT JOIN to the interviewer).
- `app/routes.py` `hr_home`: `?status=` filter, unknown value gives 400.
- `app/templates/hr.html`, `app/static/style.css`: candidates card with All / New / Planned / Done / Cancelled tabs and counts, status badges, empty states.
- `app/candidates.py`: lazy `STATUS_LABELS`. EN/PL catalogs updated.
- Tests: new `tests/test_candidate_list.py`; pages added to `tests/test_i18n.py`. Full suite at close: 643 passed.
