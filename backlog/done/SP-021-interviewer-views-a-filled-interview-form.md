# SP-021: Interviewer views a filled interview form

**Priority**: Medium
**Status**: Done

## Description
After an interview is closed (SP-020), the interviewer who conducted it can open the filled form read-only: the candidate, the date and time, and for every form entry the description, the rating and the comment. Access for HR and admin is deliberately left for a later story.

## Acceptance Criteria
- [x] The interviewer's main page has a card "Conducted interviews" listing the signed-in interviewer's own `done` interviews (newest first: candidate, area, level, date, time) with a "View" link for each, and a message when there are none.
- [x] `GET /interviewer/interviews/<id>/form` shows the candidate name, area, level, date and time and, in `sort_order`, each entry's description, its rating (the number, or the translated "No rating") and its comment (or the translated "No comment"); line breaks of a comment are kept and the text is escaped. The page has no form fields and no buttons that change data; other methods give 405.
- [x] The page works only for the signed-in interviewer's own `done` interviews; an unknown id, another interviewer's interview and an interview that is not `done` give 404. Other roles get 403 and a signed-out visitor is redirected to login. The page is added to `PAGES` in `tests/test_i18n.py`.
- [x] All text is available in EN and PL. Tests cover the list, the page with filled and empty answers, escaping, order, access and the 404 cases. CLAUDE.md is updated. Ruff and the whole test suite pass.

## Notes / Context
Depends on SP-019 and SP-020. Viewing by HR or admin, editing and printing are out of scope.

## Implementation Notes
Completed 2026-12-16.

- `app/conduct.py`: `conducted_interviews` and `GET /interviewer/interviews/<id>/form` (read-only, only the signed-in interviewer's own `done` interviews, 404 otherwise).
- `app/templates/filled_form.html` (new), "Conducted interviews" card in `interviewer.html`, styles; comments are escaped and keep line breaks; EN/PL strings added.
- Tests: new `tests/test_filled_form.py` (13 tests); page added to `tests/test_i18n.py`. Full suite at close: 727 passed.
