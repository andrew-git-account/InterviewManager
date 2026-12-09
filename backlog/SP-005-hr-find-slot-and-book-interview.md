# SP-005: HR finds a slot and books an interview

**Priority**: High
**Status**: Open

## Description
An HR representative provides the candidate's name, area, seniority and the interview duration, sees the matching free slots, and books one.

## Acceptance Criteria
- [ ] The HR search form has: candidate name (required), area, seniority and duration (30 minutes to 2 hours in 30-minute steps).
- [ ] The result lists only slots of interviewers qualified for the chosen (area, seniority), each shown as date, start-end time and interviewer name, sorted by time.
- [ ] Possible start times are on 30-minute steps inside the interviewer's availability windows, such that the whole interview fits in the window and does not overlap an already booked interview.
- [ ] If no slots are available, a clear message is shown.
- [ ] HR selects a slot and confirms; an interview is created with candidate name, interviewer, area, seniority, start, duration and the booking HR user.
- [ ] The booked time is removed from the available slots immediately; two HR users cannot book the same time for the same interviewer (the second attempt shows an error and refreshed results).
- [ ] The new interview appears on the interviewer's calendar (SP-004).
- [ ] Only HR can use this page; cancel and reschedule are out of scope for this version.
- [ ] All text and dates are available in EN and PL.

## Notes / Context
Depends on SP-001 to SP-004, SP-007 and SP-008. The booking must be validated server-side at confirmation time, not only when searching.

## Implementation Notes
_Filled in when the work is done, before moving to backlog/done/._
