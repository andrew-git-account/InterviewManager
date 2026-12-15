# SP-017: HR adds a candidate

**Priority**: Medium
**Status**: Done

## Description
HR can add a candidate in two ways: manually, by entering the necessary fields, or by importing from an external system. For the prototype the import is only a button that tells the user politely that it does not work yet.

## Acceptance Criteria
- [x] The HR page has an "Add candidate" action that opens a form with candidate name (required, trimmed, at most 100 characters), area and seniority level (selects listing all areas and levels in the active language).
- [x] Invalid input (empty or too long name, missing or unknown area or level) shows an inline error next to the field with HTTP 400, keeps what was typed, and creates nothing. When there are no areas or seniority levels yet, the form says so instead.
- [x] A valid form creates a record with status `new`, `created_by_id` the HR user, `created_at` from `clock.now()` and no slot fields, flashes a confirmation containing the name, and redirects to the HR list on the New tab, where the candidate appears. Two candidates may have the same name.
- [x] The HR page also has an "Import from external system" button. Clicking it sends a POST and returns to the HR page with a polite message that importing from an external system is not available in this prototype and that candidates can be added manually; no record is created or changed. A GET to the import address is refused with 405.
- [x] Adding and importing are for HR only: other roles get 403 and a signed-out visitor is redirected to login. Pages are added to `PAGES` in `tests/test_i18n.py`.
- [x] All text is available in EN and PL, tests cover the validation, the created record, the import message with an unchanged record count, and the access rules, CLAUDE.md describes both ways, and ruff and the whole test suite pass.

## Notes / Context
Depends on SP-015 and SP-016. Editing or deleting a candidate is not part of this story.

## Implementation Notes
Completed 2026-12-16.

- `app/hr_candidates.py` (new blueprint): `GET/POST /hr/candidates/new` (name, area, level; 400 with inline errors; inserts a `new` record) and `POST /hr/candidates/import` (prototype placeholder, flashes an info message, changes nothing).
- `app/templates/candidate_form.html` (new); Add candidate and Import buttons on `hr.html`; `.flash-info` style. EN/PL catalogs updated.
- Tests: new `tests/test_add_candidate.py` (29 tests); page added to `tests/test_i18n.py`. Full suite at close: 643 passed.
