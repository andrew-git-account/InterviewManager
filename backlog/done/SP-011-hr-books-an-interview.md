# SP-011: HR books an interview

**Priority**: High
**Status**: Done

## Description
An HR representative selects one of the free slots found by the search (SP-005) and books the interview for the candidate. Cancel and reschedule are out of scope for this version.

## Acceptance Criteria
**Booking**
- [x] Every slot in the search results has a Book button. Pressing it creates an interview with: candidate name, interviewer, area, seniority level, start time, duration and the HR user who booked it.
- [x] After booking, the HR user sees a confirmation with the candidate, interviewer, date, time and duration.
- [x] The interview is stored with foreign keys to the interviewer and the booking user (`users`), the area and the seniority level; the SP-002 and SP-003 delete rules therefore apply: an interviewer or HR user with interviews cannot be deleted, and an area or level used by an interview cannot be deleted. A test proves each with a real interview.

**Free slots after booking**
- [x] Search results no longer offer a time that overlaps an interview already booked for that interviewer; an interview that ends exactly when a slot starts does not block it.
- [x] The interviewer's windows are unchanged by a booking.

**Safety on the server**
- [x] The server checks everything again when booking, not only when searching: the user is HR, the interviewer holds the (area, seniority) qualification, the duration is valid, the start is on a 30-minute step, not before the current time (the search also offers a slot that starts exactly now) and inside the 14-day range, the whole interview lies inside the interviewer's windows, and it overlaps no booked interview of that interviewer. Any violation gives a clear translated message, books nothing, and shows the search results again.
- [x] Two bookings of the same or overlapping time for the same interviewer cannot both succeed: the check and the insert run in one database transaction that takes the write lock first, and a test books the same slot twice and an overlapping slot after one booking. The second attempt shows an error and the refreshed results.
- [x] Other roles get 403 on the booking action, and a signed-out visitor is redirected to login.
- [x] A test with a fixed "current time" covers a successful booking, each refused case above and the effect on later searches.
- [x] All text is available in EN and PL.

## Notes / Context
Depends on SP-005. The booked interviews appear on the interviewer's calendar and protect their windows in SP-012, and in the HR list in SP-006. Candidate name only, no separate candidate record. The duration is stored as the interview's start and end instants (the duration is their difference), so the two cannot disagree. Booking re-runs the SP-005 search inside the transaction and accepts only a slot it returns, so search and booking always apply the same rules.

## Implementation Notes
Completed 2026-12-10.

- `app/interviews.py`: `POST /hr/book` (HR only) re-runs `slots.find_slots` inside `availability.transaction` (`BEGIN IMMEDIATE`) and inserts only a slot the search still returns, so a taken time cannot be double-booked; success and "no longer available" are flashed and redirected to the refreshed results.
- `app/schema.sql`: `interviews` table (all references NO ACTION, so it also blocks deleting users, areas and levels in use); `app/slots.py` hides times overlapping a booked interview of the same interviewer.
- `app/templates/_slot_rows.html`: a Book button per slot.
- Tests: `tests/test_booking.py` (24 test functions, including the lock race); full suite 428 passing at the time.
