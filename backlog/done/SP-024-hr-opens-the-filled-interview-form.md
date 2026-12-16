# SP-024: HR opens the filled interview form

**Priority**: Medium
**Status**: Done

## Description
HR can open the filled interview form of a `done` interview in read-only mode, from a new action on the HR candidate list. The page shows the same content as the interviewer's read-only form (SP-021): the candidate, the interview and the rating and comment for every form entry, and additionally the name of the interviewer who conducted it.

## Acceptance Criteria
- [x] On the HR candidate list every row with status `done` has a "View form" action; rows in other statuses do not.
- [x] `GET /hr/candidates/<id>/form` (HR only) shows the candidate name, area, level, interviewer, date and time and, in `sort_order`, each entry's description, its rating (the number, or the translated "No rating") and its comment (or "No comment"); line breaks of a comment are kept and the text is escaped. The page has no form fields and no buttons that change data, other methods give 405, and a link leads back to the HR list.
- [x] An unknown id and a record that is not `done` (including a cancelled one) give 404.
- [x] Other roles get 403 (the interviewer keeps reading their own forms on their own page, SP-021, which is unchanged) and a signed-out visitor is redirected to login. The page is added to `PAGES` in `tests/test_i18n.py`.
- [x] All text is available in EN and PL. Tests cover the action, the page with filled and empty answers, escaping, order, the 404 cases and access. CLAUDE.md is updated. Ruff and the whole test suite pass.

## Notes / Context
Depends on SP-021. Admin access, editing and printing are out of scope; the filled form of a record that was cancelled after it was done stays stored but is not shown (SP-023).

## Implementation Notes
Completed 2026-12-16.

- `app/hr_candidates.py`: `filled_form` (`GET /hr/candidates/<id>/form`, HR only, `done` records only, 404 otherwise); `app/conduct.py`: `read_answers` shared with the interviewer's page (SP-021), which is unchanged.
- `app/templates/filled_form.html`: back link and an optional interviewer row; `hr.html`: View form action on `done` rows; EN/PL string added.
- Tests: new `tests/test_hr_form.py` (16 tests); page added to `tests/test_i18n.py`. Breakage checks run together with SP-023. CLAUDE.md updated. Full suite at close: 778 passed.
