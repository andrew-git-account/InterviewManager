# SP-013: Update the project status section in CLAUDE.md

**Priority**: Low
**Status**: Done

## Description
The "Project status" section of CLAUDE.md still says "The repository has no code yet" and asks for the file to be updated once the project is scaffolded. The prototype is now implemented (SP-001 to SP-012 are Done), so the section misleads anyone, human or agent, who reads it first. It should describe the current state.

## Acceptance Criteria
- [x] The sentence "The repository has no code yet" and the instruction to update the file after scaffolding are gone from CLAUDE.md.
- [x] The "Project status" section states that the v1 prototype is implemented, lists what it covers (admin catalogs and users, interviewer availability calendar with booked interviews, HR slot search, booking and interview list, Polish and English UI) and repeats that cancel and reschedule are out of scope.
- [x] The section points to `backlog/done/` for the history of what was built and to `backlog/` for open stories.
- [x] No statement in the section contradicts the code or the other sections of CLAUDE.md; every command and path it mentions exists.
- [x] No file other than CLAUDE.md and this story changes, and the full test suite still passes.

## Notes / Context
Documentation only; no behavior changes. Found while closing SP-001 to SP-012. The "Last SP number" line must not be edited by hand beyond what the create-requirement skill does.

## Implementation Notes
Completed 2026-12-10.

- `CLAUDE.md`: the "Project status" section no longer says there is no code. It states that the v1 prototype is implemented (SP-001 to SP-012), lists what each role can do, repeats that cancel and reschedule are out of scope, and points to `backlog/done/` and `backlog/`. The "Last SP number" counter was raised to 013 by the create-requirement step.
- No code, template, translation or dependency changes.
- Tests: none added (documentation only); the full suite still passes (536).
