# SP-022: Conduct an interview at any time

**Priority**: Medium
**Status**: In Testing

## Description
SP-020 lets an interviewer conduct and close an interview only from its start time on. For the prototype this is dropped: the interviewer can conduct and close any of their own `planned` interviews at any time, so the interview form can be tried on a freshly booked interview. Every other rule of SP-020 stays.

## Acceptance Criteria
- [x] Every row of the "Interviews to conduct" card on `/interviewer`, including an interview that starts later, has a "Conduct" button.
- [x] `GET` and `POST /interviewer/interviews/<id>/conduct` work for an own `planned` interview whether or not it has started: the form opens and closing stores the answers and makes the interview `done`. The redirect with the message "This interview has not started yet." no longer exists and the string is removed from the catalogs.
- [x] All other SP-020 rules are unchanged: only the assigned interviewer, only a `planned` interview (otherwise a redirect with "Only a planned interview can be conducted."), 404 for an unknown or another interviewer's interview, validation, the race-safe close, access (403 for other roles, login for signed-out visitors).
- [x] The tests of the not-started case are replaced by tests that an interview in the future can be opened and closed, and that the button is on every row; CLAUDE.md (interviewer rules and the conducting note) is updated; all text is available in EN and PL; ruff and the whole test suite pass.

## Notes / Context
Changes the decision made in SP-020 ("from the start time on"). A closed interview stays a normal `done` record that takes up its time. Restoring the start-time rule later means bringing back the check in `_blocked` in `app/conduct.py` and the button condition. Depends on SP-020.

## Implementation Notes
_Filled in when the work is done, before moving to backlog/done/._
