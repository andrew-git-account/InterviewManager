# SP-023: HR cancels an interview

**Priority**: High
**Status**: Done

## Description
HR can cancel a candidate's interview record from any status except `cancelled` (`new`, `planned` or `done`). The action is irreversible, so it asks for confirmation on its own page first. A cancelled record keeps its data (candidate, area, level, the slot it had, the answers of a conducted interview) but no longer takes up time, and nobody can arrange, book or conduct it again. This builds the cancel that was left out of scope earlier.

## Acceptance Criteria
- [x] On the HR candidate list every row whose status is not `cancelled` has a "Cancel" action; rows of cancelled candidates have no such action.
- [x] The action opens a confirmation page `GET /hr/candidates/<id>/cancel` showing the candidate name, area, level, the status, and, when the record has a slot, the interviewer, date and time, with a warning that cancelling cannot be undone. It has a "Cancel interview" button (a POST) and a "Back" link to the list that changes nothing. An unknown id gives 404; a record that is already `cancelled` redirects to `/hr` with the translated message "This interview is already cancelled." and nothing changes.
- [x] `POST /hr/candidates/<id>/cancel` (HR only) sets the status to `cancelled` inside one write-locked transaction with `UPDATE ... WHERE id = ? AND status <> 'cancelled'` and a rowcount check; the name, area, level, slot fields and any answers are kept. Success flashes "Interview cancelled: <candidate>." and redirects to `/hr?status=cancelled`. A second or simultaneous cancel of the same record gets "This interview is already cancelled." and changes nothing.
- [x] After cancelling a `planned` or `done` record its time is free again: the slot search offers it, and the interviewer's window can be shrunk or removed over it (all queries that read a slot already ignore `cancelled`). The record disappears from the interviewer's "Interviews to conduct" or "Conducted interviews" card and from the interviewer's calendar, its filled form gives 404 for the interviewer, and the scheduled-interviews page (SP-006) no longer lists it. The HR tab counts are updated and the record shows as Cancelled on the Cancelled tab.
- [x] A cancelled record cannot be arranged, booked or conducted (the existing checks for a not `new` or not `planned` record refuse it).
- [x] Only HR can use these pages and the action; other roles get 403 and a signed-out visitor is redirected to login. The confirmation page is added to `PAGES` in `tests/test_i18n.py`.
- [x] All text is available in EN and PL. Tests cover the action on each status, the confirmation page, cancelling from each status, the kept data, the freed time, the effects on the interviewer pages and the SP-006 list, the double and simultaneous cancel, and access. CLAUDE.md is updated (HR rules, "Cancel and reschedule are out of scope" wording, a note on cancelling). Ruff and the whole test suite pass.

## Notes / Context
Depends on SP-015 to SP-022. The cancel action does not ask for a reason; rescheduling is still out of scope. The Cancel action of the HR list is the status `cancelled`; the buttons of the interviewer's form keep the words "Close interview" and "Back".

## Implementation Notes
Completed 2026-12-16.

- `app/hr_candidates.py`: `cancel` (`GET/POST /hr/candidates/<id>/cancel`, HR only): GET shows a confirmation page; POST sets `cancelled` in a `BEGIN IMMEDIATE` transaction with `UPDATE ... WHERE id = ? AND status <> 'cancelled'` and a rowcount check; an already cancelled record redirects to `/hr` with "This interview is already cancelled."; success redirects to `/hr?status=cancelled`. `_candidate` also returns the interviewer, start and end.
- `app/templates/candidate_cancel.html` (new), `hr.html` (Cancel action on every non-cancelled row); EN/PL strings added. No data is changed except the status; every slot-reading query already ignores `cancelled`.
- Tests: new `tests/test_cancel.py` (31 tests: actions per status, confirmation page, kept data, freed time, window protection, interviewer pages, SP-006 list, repeated and simultaneous cancel, access); page added to `tests/test_i18n.py`. Nine deliberate-breakage checks run, all caught. CLAUDE.md updated (cancel no longer out of scope). Full suite at close: 778 passed.
