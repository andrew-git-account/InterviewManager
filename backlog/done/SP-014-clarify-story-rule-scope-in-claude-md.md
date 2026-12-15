# SP-014: Clarify the scope of the "no change without a story" rule in CLAUDE.md

**Priority**: Low
**Status**: Done

## Description
CLAUDE.md says "no change without a story" and lists almost everything in the repository, including "behavior-relevant documentation", which leaves it unclear what needs a story. The rule should be stated precisely: every change that modifies the application must be made under a backlog story. Changes that do not modify the application (for example this guidance file, the backlog files themselves, a README or other notes) do not need one.

## Acceptance Criteria
- [x] The rule in CLAUDE.md says that changes which modify the application must be made through a backlog story, and no longer says that every change in the repository needs one.
- [x] The rule defines "modifies the application" with a concrete list: code, templates, styles and static assets, translation catalogs, database schema, dependencies, and runtime configuration; tests count as part of the change they cover.
- [x] The rule names what does not need a story: edits to CLAUDE.md, backlog files (handled by the sdlc skills) and documentation that does not describe changed behavior, such as a README.
- [x] The existing procedure is kept: with no covering story, create one with `/sdlc:create-requirement` and verify it with `/sdlc:verify-requirement` before implementing, never write the story afterwards, and drive status changes through the skills.
- [x] No sentence elsewhere in CLAUDE.md contradicts the new wording, and no file other than CLAUDE.md and this story changes.

## Notes / Context
Documentation only; no behavior changes. Requested by the project owner. Because the current rule still applies, this change itself is made under this story. The "Last SP number" line is only changed by the create-requirement step.

## Implementation Notes
Completed 2026-12-15.

- `CLAUDE.md`: the rule "no change without a story" is now "every change that modifies the application is made under a backlog story". It lists what modifies the application (code, templates, styles and static assets, translation catalogs, database schema, dependencies, runtime configuration such as `app/config.py`), says that tool settings (ruff and pytest sections of `pyproject.toml`, `.claude/launch.json`) do not count, and that tests and documentation describing a changed behavior belong to that change's story. Edits to `CLAUDE.md`, backlog files and documentation not tied to a behavior change (such as a README) need no story. The procedure (create, verify, then implement; never write the story afterwards; status changes through the skills) is unchanged. The "Last SP number" counter was raised to 014 by the create-requirement step.
- No code, template, translation or dependency changes.
- Tests: none added (documentation only); the test suite was not re-run.
