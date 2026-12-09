# SP-004: Interviewer availability calendar

**Priority**: High
**Status**: Open

## Description
An interviewer sees a calendar covering the next two weeks and marks, with the mouse, the time windows in which they can conduct interviews.

## Acceptance Criteria
- [ ] The interviewer home page shows a time-grid calendar (FullCalendar) for the next 14 days, in the active language and the configured time zone.
- [ ] Dragging across a time range creates an availability window; windows can be at any time of day (not limited to working hours), snap to 30-minute steps and are at least 1 hour long.
- [ ] A window can be moved, resized or deleted with the mouse; changes are saved to the database and persist after reload.
- [ ] Windows cannot be created in the past or beyond the two-week range; overlapping windows are merged or rejected with a clear message.
- [ ] Windows that contain a booked interview cannot be deleted, and cannot be shrunk or moved so that the interview falls outside; the free parts can still be changed.
- [ ] Booked interviews are shown on the calendar, visually distinct from availability, with the candidate name, time and duration.
- [ ] An interviewer sees and edits only their own calendar.
- [ ] All text, including calendar labels and day/month names, is available in EN and PL.

## Notes / Context
Depends on SP-001 and SP-008. Interview booking itself is in SP-005; this story must display bookings once they exist. Server-side validation is required in addition to UI constraints.

## Implementation Notes
_Filled in when the work is done, before moving to backlog/done/._
