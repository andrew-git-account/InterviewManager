# SP-003: Admin manages users and interviewer qualifications

**Priority**: High
**Status**: Open

## Description
The admin creates and manages users (interviewer, hr, admin) and defines for each interviewer which kinds of interviews they can conduct, as a set of (area, seniority) qualifications.

## Acceptance Criteria
- [ ] The admin can create, edit and delete users with a display name and a role (admin, interviewer, hr).
- [ ] New users appear on the login page.
- [ ] For an interviewer, the admin can add and remove qualifications, each an (area, seniority) pair chosen from the existing lists; an interviewer may have many qualifications.
- [ ] The same (area, seniority) pair cannot be added twice for one interviewer.
- [ ] Deleting a user who has availability windows or interviews is refused with a clear message, or handled by a documented rule agreed in the story.
- [ ] The users list shows each interviewer's qualifications in the active UI language.
- [ ] Non-admin roles cannot access these pages.
- [ ] All text is available in EN and PL.

## Notes / Context
Depends on SP-001, SP-002, SP-007 and SP-008. Open point to settle during verification: exact behaviour when deleting a user with existing data (block vs. deactivate).

## Implementation Notes
_Filled in when the work is done, before moving to backlog/done/._
