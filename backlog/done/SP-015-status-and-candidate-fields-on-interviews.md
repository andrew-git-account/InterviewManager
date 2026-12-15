# SP-015: Status and candidate fields on interviews

**Priority**: High
**Status**: Done

## Description
HR will work with candidates, and a candidate is an interview record with a status: `new` (no interview arranged yet), `planned`, `done` or `cancelled`. This story changes the `interviews` table to hold that: candidate fields, a stored status, and slot fields that stay empty until an interview is arranged. The existing free-text slot search and booking keep working on the new model, so the application stays usable until SP-018 replaces them. Nothing sets `done` or `cancelled` yet; cancel and marking as done are separate, later stories.

## Acceptance Criteria
- [x] The `interviews` table stores: `candidate_name`, `area_id`, `seniority_id` (foreign keys, default NO ACTION), `status` (`new`, `planned`, `done` or `cancelled`, enforced by a CHECK constraint), `created_by_id` (foreign key to users), `created_at` (UTC text) and the nullable slot fields `interviewer_id`, `booked_by_id`, `start_utc`, `end_utc` (foreign keys to users, default NO ACTION).
- [x] The database refuses a `new` record that has any slot field, a `planned` or `done` record that lacks any slot field, any record with only some of the four slot fields, and any slot with `end_utc` not after `start_utc`.
- [x] On startup, an existing `interviews` table without a `status` column is dropped and created again in the new shape, and its rows are lost on purpose; users, availability windows, areas, seniority levels and qualifications are untouched. Starting the application again does not drop the table again. A test starts the application on a database that has the old table.
- [x] The existing free-text search and booking still work: a booking inserts a record with status `planned`, `created_by_id` and `booked_by_id` set to the HR user, `created_at` from `clock.now()`, and the chosen interviewer and times.
- [x] Only records with status `planned` or `done` take up time: the slot search, the interviewer calendar list, the window protection (SP-012) and the scheduled-interviews page (SP-006) ignore records with status `new` or `cancelled`. Tests insert such records directly and show they have no effect.
- [x] The four status values are defined once in Python, for later stories to use.
- [x] Deleting a user, an area or a seniority level that an interview record refers to is still refused.
- [x] CLAUDE.md (the Booking note and the dev-database note) describes the new table and the one-time drop of old interviews; no new user-visible text is added, so no catalog change is needed; ruff and the whole test suite pass with the adapted tests.

## Notes / Context
Cancel is out of scope for now; when built it will work from any status except `cancelled`. Marking as done is meant for the recruiter (the interviewer) and is also a later story. Existing data may be deleted, so no migration is written. The unplanned (`new`) record is later shown to HR as a candidate (SP-016).

## Implementation Notes
Completed 2026-12-16.

- `app/schema.sql`: `interviews` is now the candidate / interview record (`candidate_name`, `area_id`, `seniority_id`, `status` new/planned/done/cancelled, `created_by_id`, `created_at`, nullable slot fields) with CHECK constraints (slot all-null or all-set; new has no slot, planned and done have one).
- `app/db.py`: `_drop_old_interviews` drops an `interviews` table without a `status` column once at start (old data intentionally discarded).
- `app/candidates.py` (new): status constants and `SCHEDULED_SQL`.
- `app/slots.py`, `app/availability.py`, `app/interviews.py`: every query that reads a slot filters with `SCHEDULED_SQL` (planned and done only); booking inserts a `planned` record.
- Tests: new `tests/test_interview_status.py` (35 tests); direct inserts adapted in calendar, list and booking tests. Full suite at close: 643 passed.
