# SP-012: Booked interviews on the calendar and protection of booked windows

**Priority**: Medium
**Status**: Done

## Description
The interviewer's calendar (SP-004) also shows the interviews that HR has booked for them (SP-011), and availability windows that hold a booked interview can no longer be changed in a way that would leave the interview outside the interviewer's availability.

## Acceptance Criteria
**Showing interviews**
- [x] The interviewer's calendar shows each interview booked for the signed-in interviewer at its start time and length, visually distinct from availability windows, with the candidate name, the area and the seniority level (in the active language) and the time range.
- [x] Interviews are read-only on the calendar: they cannot be dragged, resized or deleted.
- [x] An interviewer sees only their own interviews; the endpoint that lists calendar entries returns nothing of other users, and other roles get 403.

**Protecting booked windows**
- [x] A change to a window (delete, shrink, move or resize) is refused when, after the change, any booked interview of that interviewer would not lie completely inside the union of their windows. The server returns HTTP 400 with a translated message, nothing is saved, and the calendar returns to the previous state.
- [x] Parts of a window that hold no interview can still be changed: shrinking a window to the extent of the interviews inside it, extending a window, and deleting a window whose interviews are covered by another window are all allowed.
- [x] Merging of overlapping or touching windows (SP-004) keeps working and never uncovers an interview.
- [x] Automated tests cover: delete of a window with an interview (refused), shrink to exactly the interview (allowed), shrink below it (refused), move away (refused), deleting one of two windows that both cover an interview (allowed), an interview spanning two touching windows, and the calendar listing for the owner and for other users.
- [x] All text is available in EN and PL.

## Notes / Context
Depends on SP-004 and SP-011. Split from the original SP-004 because bookings do not exist before SP-011. The protection is enforced on the server; the calendar only reflects the server's answer.

## Implementation Notes
Completed 2026-12-10.

- `app/availability.py`: `GET /interviewer/availability/interviews` lists the signed-in interviewer's own interviews; `_ensure_interviews_covered` runs after a move, resize or delete inside the same transaction and refuses (HTTP 400, rolled back, translated message naming the interview) a change that would leave an interview outside the union of the interviewer's windows.
- `app/static/availability.js`, `app/templates/interviewer.html`, styles: interviews as blue read-only calendar entries rendered with text nodes only, plus a legend.
- Tests: `tests/test_interview_calendar.py` (29 cases); full suite 457 passing at the time.
