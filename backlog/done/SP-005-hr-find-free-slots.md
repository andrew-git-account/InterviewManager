# SP-005: HR finds free interview slots

**Priority**: High
**Status**: Done

## Description
An HR representative provides the candidate's name, area, seniority and the interview duration, and sees the free slots of the interviewers who can conduct such an interview. Booking a slot is a separate story (SP-011).

## Acceptance Criteria
**Search form**
- [x] The HR page has a search form with: candidate name (required, trimmed, at most 100 characters), area and seniority level (selects filled from the SP-002 lists, shown in the active language) and duration (30 minutes to 2 hours in 30-minute steps, default 1 hour). It is submitted with GET, so the result page can be reloaded and bookmarked.
- [x] Missing or invalid values (empty name, unknown area or level, duration outside the allowed values) show an inline error and no results.

**Which slots are found**
- [x] Only interviewers who have the exact (area, seniority) pair chosen in the form as a qualification (SP-003) are considered.
- [x] A slot is a start time on a 30-minute clock step (:00 or :30, in the configured time zone) such that the whole interview, from the start for the chosen duration, fits inside one of the interviewer's availability windows (SP-004).
- [x] Only slots that start at the current time or later and fall inside the 14-day range of SP-004 (today to today plus 13 days) are offered.
- [x] A window shorter than the duration offers nothing; a window exactly as long as the duration offers one slot.

**Result list**
- [x] The results are listed by date, then start time, then interviewer name, each row showing the date, the start and end time and the interviewer's name; dates and times are formatted for the active language in the configured time zone.
- [x] When nothing is found, a clear message is shown.
- [x] The candidate name and the search values stay in the form above the results.

**General**
- [x] Only HR can use the page and the search: other roles get 403, a signed-out visitor is redirected to login.
- [x] A test with a fixed "current time" covers: qualified and unqualified interviewers, exact fit, too-short windows, slots in the past, the range limit and the 30-minute alignment when the current time is not on a step.
- [x] All text is available in EN and PL.

## Notes / Context
Depends on SP-001, SP-003, SP-004, SP-007 and SP-008. Results are plain slots without a Book action; SP-011 adds booking and removes already booked times from the results. The candidate name is part of the search form so that it can be carried into the booking. No upper limit on the number of results in v1. The tests use the same injectable "current time" as SP-004.

## Implementation Notes
Completed 2026-12-10.

- `app/slots.py`: `find_slots` and `parse_search`; start times on the :00/:30 grid inside availability windows of interviewers holding the exact (area, seniority) pair, not before now, within the 14-day range; sorted by start then interviewer name.
- `app/routes.py`, `app/templates/hr.html`, `_slot_rows.html`: HR search form (GET) with inline validation errors and a results table; `app/i18n.py` gains the `time_local` filter.
- Tests: `tests/test_slots.py`; full suite 382 passing at the time.
