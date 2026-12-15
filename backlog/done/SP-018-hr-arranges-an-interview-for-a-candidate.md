# SP-018: HR arranges an interview for a candidate

**Priority**: High
**Status**: Done

## Description
HR arranges the interview for a candidate who is still `new`: the free slots are found for that candidate's area and seniority level, HR chooses a duration and one slot, and the candidate becomes `planned`. This replaces the free-text search and the name-based booking that SP-005 and SP-011 delivered.

## Acceptance Criteria
- [x] On the HR list every `new` candidate has an "Arrange interview" action; candidates in other statuses do not.
- [x] The action opens a page for that candidate that shows the name, area and level and a duration select (30 minutes to 2 hours in 30-minute steps, 1 hour by default), and lists the free slots (date, time and interviewer) for the candidate's area and level and the chosen duration, using the existing slot rules (qualification, 30-minute grid, windows, range, no overlap with a planned or done interview). An invalid duration shows an inline error with HTTP 400. An unknown candidate gives 404; for a candidate who is not `new`, HR is redirected to the list with the translated message "An interview can only be arranged for a new candidate." and nothing changes.
- [x] Choosing a slot books it with a POST by HR only. Inside one write-locked transaction the search is repeated, and the record is changed to `planned` with the interviewer, start, end and `booked_by_id` set only if it is still `new` and the search returns that exact interviewer and start. A taken slot gives the translated message "That time is no longer available. Please choose another." and returns to the refreshed arrange page without any change; a candidate who is no longer `new` gives "An interview can only be arranged for a new candidate." and returns to the list without any change; two bookings for the same candidate cannot both succeed.
- [x] After a successful booking a confirmation (candidate, interviewer, date, time, duration) is shown and HR returns to the list, where the candidate is `planned`; the interview appears on the interviewer's calendar with the candidate's name (SP-012) and on the scheduled-interviews page (SP-006).
- [x] The free-slot search card on the HR page and the old name-based booking are removed; `slots.find_slots` and its rules are unchanged.
- [x] Only HR can use these pages; other roles get 403 and a signed-out visitor is redirected to login. The new page is added to `PAGES` in `tests/test_i18n.py`.
- [x] All text is available in EN and PL, the search and booking tests are rewritten for the candidate flow, tests also cover the race and the repeated booking, CLAUDE.md (HR rules, Slot search and Booking notes) is updated, and ruff and the whole test suite pass.

## Notes / Context
Depends on SP-015, SP-016 and SP-017 (to have candidates to arrange). Rearranging or cancelling an interview is out of scope.

## Implementation Notes
Completed 2026-12-16.

- `app/hr_candidates.py`: `GET /hr/candidates/<id>/arrange` (free slots for the candidate's area and level, duration picker, 400 / 404 / not-new handling) and `POST /hr/candidates/<id>/book` (re-runs `find_slots` in a `BEGIN IMMEDIATE` transaction, updates the record to `planned` only while still `new`, with a guarded `UPDATE` and rowcount check).
- `app/templates/candidate_arrange.html` (new), `_slot_rows.html`, `hr.html` (Arrange interview link on new rows; slot-search card removed), `app/routes.py` (search logic removed), `app/slots.py` (`parse_search` removed, `valid_duration` added), `app/interviews.py` (old `POST /hr/book` removed; only the SP-006 list remains).
- EN/PL strings added; CLAUDE.md HR, slot search, booking and list notes updated; dev database's old interviews dropped on the schema change as approved.
- Tests: new `tests/test_arrange.py` (18 tests); `tests/test_booking.py` and `tests/test_slots.py` rewritten for the candidate flow; other tests adapted. Nine deliberate-breakage checks run (eight caught, one equivalent mutant). Full suite at close: 643 passed.
