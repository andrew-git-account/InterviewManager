# SP-003: Admin manages users and interviewer qualifications

**Priority**: High
**Status**: In Testing

## Description
The admin creates and manages users (interviewer, hr, admin) and defines for each interviewer which kinds of interviews they can conduct, as a set of (area, seniority) qualifications.

## Acceptance Criteria
**Users**
- [x] A Users page at `/admin/users` lists all users with name and role (role shown in the active language) and has an add form with a display name and a role (admin, interviewer, hr).
- [x] The display name is required, trimmed, at most 100 characters and unique among users, ignoring case; violations show an inline error and nothing is saved.
- [x] The admin can rename a user and change the role, subject to the rules below.
- [x] New users appear on the login page, and a renamed user appears there under the new name.
- [x] The admin cannot delete their own account, and the last remaining admin can be neither deleted nor changed to another role; each refusal shows a clear message.
- [x] A user who has availability windows or interviews cannot be deleted; a message explains why. Later stories enforce this by declaring a foreign key to `users(id)` (default NO ACTION) in the availability and interview tables, and this story handles the resulting database error the same way as in SP-002.
- [x] Deleting a user who has only qualifications succeeds and deletes those qualifications too.
- [x] A user's role cannot be changed away from interviewer while the user has qualifications, availability windows or interviews; a message explains why.

**Qualifications**
- [x] The edit page of an interviewer has a Qualifications section listing their (area, seniority) pairs in the active language, with a form of two selects (area and seniority level, filled from the existing lists) to add a pair, and a Remove button per pair. Only interviewers have this section.
- [x] An interviewer may have many qualifications; the same (area, seniority) pair cannot be added twice for one interviewer (a message is shown).
- [x] When no areas or no seniority levels exist yet, the add form is replaced by a message that points to the corresponding SP-002 list.
- [x] The Users list shows each interviewer's qualifications as "Area, Seniority" pairs in the active UI language, and shows an empty-state text for an interviewer without any.
- [x] An area or seniority level used by a qualification cannot be deleted (this is the existing SP-002 rule; a test proves it with a real qualification).

**General**
- [x] Non-admin roles get HTTP 403 on all these pages and actions, and signed-out visitors are redirected to login.
- [x] All text is available in EN and PL.

## Notes / Context
Depends on SP-001, SP-002, SP-007 and SP-008. Decisions taken at verification: users are deleted only when unused (no deactivation in v1); user names are unique so the login list is unambiguous; the qualification table has foreign keys to `users`, `areas` and `seniority_levels`, and deleting a user cascades only to that user's qualifications. Validation messages and the delete-refusal pattern follow SP-002.

## Implementation Notes
_Filled in when the work is done, before moving to backlog/done/._
