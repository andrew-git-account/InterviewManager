# SP-009: Visual styling with brand palette

**Priority**: Medium
**Status**: Done

## Description
Give the application a consistent, colorful look based on the colors of https://primaris.eu/en/home, so it is pleasant to present to the Polish-speaking audience. This is a visual change only; no behavior changes.

## Acceptance Criteria
- [x] One stylesheet, `app/static/style.css`, is linked from the base layout and therefore applies to every page, including the login and 403 pages; it is served without signing in.
- [x] The stylesheet loads nothing from the internet (no CDN, no web fonts); Montserrat and Open Sans are used only when installed, with system fallbacks.
- [x] All colors are CSS variables defined at the top of the stylesheet. The palette starts from the reference site: magenta accent `#d10077`, text `#212529`, light grey lines `#dcdfe4` and `#eaedf2`, with teal and blue for roles.
- [x] The header has a gradient background, the brand name as a link to the home page, the `PL | EN` switcher with the active language highlighted, and for a signed-in user a role badge, the user name and the Log out button.
- [x] Each role has its own color, used the same way in the header badge and on the login cards: admin magenta, interviewer green, HR blue.
- [x] The login page shows the users as cards with the name and the role badge; the admin home page shows its links as tiles.
- [x] Content sits in cards; tables, buttons (primary, outline, danger), form fields (with focus and error states) and flash messages (success green, error red) share one style; the 403 page shows a large "403".
- [x] At a 375 px wide screen the header stacks, the page does not scroll sideways, and tables scroll inside their own container if needed.
- [x] Behavior is unchanged: all tests pass, with only the assertions that depended on the old markup adjusted, and a test checks that the stylesheet is served without login.
- [x] CLAUDE.md describes the styling approach and the classes to reuse.

## Notes / Context
Only the colors and fonts of the reference page were taken; no logo or other branding. The change was made before this story was written, which is why the story is retroactive; CLAUDE.md now requires a story before any change. Checked by eye in the browser on desktop and phone sizes, in both languages; there is no automated visual test.

## Implementation Notes
Completed 2026-12-10.

- `app/static/style.css`: one hand-written stylesheet with the primaris.eu-based palette as CSS variables and reusable classes (card, btn, badge, field, table-wrap, tiles, flash); no build step, no external assets.
- Templates restyled to use these classes; CLAUDE.md gains the styling notes and the no-change-without-story rule.
- Tests that assert on markup were updated together with the templates.
