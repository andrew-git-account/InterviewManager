# SP-007: Internationalization (Polish and English)

**Priority**: High
**Status**: Done

## Description
Add multi-language support so every page can be shown in Polish (default) or English, with a language switcher and locale-aware date and time formatting.

## Acceptance Criteria
- [x] Flask-Babel is configured with `pl` and `en` catalogs; the documented commands extract, update and compile the catalogs.
- [x] On the first visit without a stored choice the UI is in Polish.
- [x] An EN | PL switcher is visible in the header of every page; selecting a language reloads the page in that language.
- [x] The language choice is stored in a cookie and applies to all following pages, including after the browser is closed and reopened.
- [x] Dates and times are formatted by the active locale (for example `10.12.2026 14:30` in Polish and the English format in English) in the configured time zone (SP-001).
- [x] An automated test renders every existing page in both languages and fails if a translation key is missing or untranslated in either catalog.
- [x] Documentation in CLAUDE.md explains how to add a new translated string.

## Notes / Context
Depends on SP-001. Every later story must keep its own text complete in both languages. Admin-defined names (areas, seniority levels) are stored data and are handled in SP-002, not in the catalogs. Candidate and user names are never translated.

## Implementation Notes
Completed 2026-12-10.

- `app/i18n.py`: Flask-Babel with a cookie-based locale (`lang`, Polish default, `Accept-Language` ignored), `/lang/<code>?next=` with a local-path check, and the `datetime_local` / `date_local` filters in the configured time zone.
- `app/templates/base.html`: EN | PL switcher on every page; `babel.cfg`, `app/translations/{pl,en}` catalogs (committed `.mo`); `requirements.txt` adds Flask-Babel.
- Tests: `tests/test_i18n.py` fails on a missing or empty translation, a Polish string identical to English, or a stale `.mo`, and renders every page in both languages.
