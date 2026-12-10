# SP-002: Admin manages areas and seniority levels

**Priority**: High
**Status**: In Testing

## Description
The admin defines the interview areas (e.g. Java development, Business Analyst) and seniority levels (e.g. Senior, Regular, Junior) that are used for interviewer qualifications and candidate searches.

## Acceptance Criteria
- [x] The admin can create, rename and delete areas; each area has an English name and a Polish name, both required.
- [x] The admin can create, rename and delete seniority levels with English and Polish names, both required.
- [x] Seniority levels are seeded with Senior, Regular and Junior (with Polish names).
- [x] Lists show the name in the active UI language.
- [x] An area or seniority level that is used by an interviewer qualification or an interview cannot be deleted; the admin sees a clear message.
- [x] Duplicate names within the same language are rejected.
- [x] Non-admin roles cannot access these pages.
- [x] All text is available in EN and PL.

## Notes / Context
Depends on SP-001, SP-007 and SP-008. Names are stored as data in both languages, not in gettext catalogs.

## Implementation Notes
_Filled in when the work is done, before moving to backlog/done/._
