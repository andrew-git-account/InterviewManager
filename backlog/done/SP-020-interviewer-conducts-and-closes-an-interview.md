# SP-020: Interviewer conducts and closes an interview

**Priority**: High
**Status**: Done

## Description
An interviewer conducts a planned interview and fills in the interview form about the candidate: for every form entry (SP-019) an optional rating from 1 to 5 and an optional comment. Closing the form moves the interview to `done`; going back leaves the interview as it was and returns to the interviewer's main page. This delivers the "done" transition that was left for later, set by the interviewer who conducts the interview.

## Acceptance Criteria
- [x] The interviewer's main page `/interviewer` has a card "Interviews to conduct" listing the signed-in interviewer's own `planned` interviews sorted by start (candidate, area, level, date, time). An interview that has already started has a "Conduct" button; one that has not started has none. The card has a message when the list is empty. Other interviewers' interviews are not listed.
- [x] `GET /interviewer/interviews/<id>/conduct` shows the candidate name, area, level, date and time, then one block per form entry in `sort_order`: the entry's description (active language), a rating choice (radio buttons 1 to 5 plus a selected "No rating") and a comment text area. The page has a "Close interview" button and a "Back" link to `/interviewer` that saves nothing; the button and link are not called "cancel", which is a separate status.
- [x] `POST` on the same URL closes the interview: one answer row per entry is stored (rating 1 to 5 or NULL, comment trimmed, empty becomes NULL, at most 2000 characters) and the interview becomes `done`, all in one write-locked transaction with `UPDATE ... WHERE id = ? AND status = 'planned' AND interviewer_id = <signed-in user>` and a rowcount check. All fields may be left empty. After success a confirmation is shown and the interviewer returns to `/interviewer`.
- [x] A rating that is not empty or an integer 1 to 5, a comment longer than 2000 characters, or a posted entry id that does not exist gives HTTP 400 with inline errors, keeps the typed values, and changes nothing.
- [x] Opening or posting for an interview before it has started redirects to `/interviewer` with the translated message that the interview has not started yet, and changes nothing. For an interview that is not `planned` (already `done`, `cancelled`, `new`) the user is redirected with a translated message and nothing changes; a double submit therefore stores the answers once. An unknown interview and an interview of another interviewer give 404.
- [x] Only interviewers can use these pages; other roles get 403 and a signed-out visitor is redirected to login. The page is added to `PAGES` in `tests/test_i18n.py`.
- [x] A `done` interview still takes up its time (slot search, calendar, window protection, scheduled-interviews page) and shows as Done on the HR candidate list.
- [x] All text is available in EN and PL (candidate names and comments are data and are escaped, never translated). Tests cover the list, the form, closing with and without answers, validation, the not-started and not-planned cases, the double submit and a race between two closes, access, and the effects on the HR list. CLAUDE.md is updated (domain rules and an architecture note). Ruff and the whole test suite pass.

## Notes / Context
Depends on SP-015 and SP-019. "From the start time on" uses `clock.now()`. Saving a draft is out of scope: Back discards what was typed. Editing a closed interview is out of scope. Reading the filled form later is SP-021.

## Implementation Notes
Completed 2026-12-16.

- `app/conduct.py` (new blueprint): `interviews_to_conduct`, `GET/POST /interviewer/interviews/<id>/conduct` (rating-<entry> and comment-<entry> fields; 400 with inline errors for a bad rating, a comment over 2000 characters or an unknown entry; closing in one `BEGIN IMMEDIATE` transaction with a guarded `UPDATE ... AND status = 'planned' AND interviewer_id = ?` and one answer row per entry); 404 for an unknown or another interviewer's interview, redirect with a message for a non-planned one.
- `app/templates/conduct.html` (new), `interviewer.html` ("Interviews to conduct" card), `app/routes.py`, `app/static/style.css`; EN/PL strings added.
- Tests: new `tests/test_conduct.py` (38 tests, including a race and the effects on slots and the HR list); pages added to `tests/test_i18n.py`. Eleven deliberate-breakage checks run (all caught after the race test was strengthened). CLAUDE.md updated. Full suite at close: 727 passed.
