# SP-019: Interview form entries and answers

**Priority**: High
**Status**: Done

## Description
Store the interview form the interviewer fills in when conducting an interview. The form is a fixed list of entries; each entry has only a description (displayed text, in Polish and English). For every closed interview the interviewer's answer to each entry is stored: an optional rating (1 to 5) and an optional comment. For the prototype the entries are seeded and there is no screen to edit them; configuring the form per area and seniority level is a later story. This story is data only; the screens come in SP-020 and SP-021.

## Acceptance Criteria
- [x] A table `form_entries` exists with `id`, `description_en`, `description_pl` (both NOT NULL, not empty) and `sort_order`.
- [x] When the table is first created it is seeded with four entries, in this order: Polish "Opis wymagań", "Priorytetyzacja", "Definicja procesu", "Opis procesu"; English "Requirements description", "Prioritisation", "Process definition", "Process description". Entries deleted later (in the database) do not come back at the next start, and the seed does not run again when the table already exists.
- [x] A table `interview_answers` exists with `interview_id` (foreign key to `interviews(id)`), `entry_id` (foreign key to `form_entries(id)`), `rating` (NULL, or a value of type integer between 1 and 5, enforced by a CHECK that also uses `typeof(rating) = 'integer'`, since SQLite would otherwise accept 2.5) and `comment` (NULL or text); the pair (`interview_id`, `entry_id`) is unique. Both foreign keys have the default NO ACTION, so an entry that has answers and an interview that has answers cannot be deleted.
- [x] Starting the application on a database that already has data keeps that data (the tables are only added); starting twice changes nothing.
- [x] A helper returns the entries in `sort_order` with the description of the active language (like `localized_name` does for areas: the English text when the language is English, otherwise the Polish one).
- [x] Tests cover the seed (texts and order, both languages), that it runs once, the CHECK on rating (0, 6 and a non-integer are refused; 1 to 5 and NULL are accepted), the unique pair, both foreign keys, and that existing data survives a restart. CLAUDE.md gets an architecture note. Ruff and the whole test suite pass.

## Notes / Context
Entries have no title on purpose (simplified by the user); the description is the displayed text. The English wording is a translation of the Polish text given by the user and can be corrected. Editing an entry later would change how finished interviews read; accepted for the prototype. Depends on SP-015 (interview records).

## Implementation Notes
Completed 2026-12-16.

- `app/schema.sql`: new tables `form_entries` (description in EN and PL, `sort_order`) and `interview_answers` (unique per interview and entry; `rating` NULL or an integer 1 to 5, checked with `typeof`; `comment`), both references NO ACTION.
- `app/db.py`: `FORM_ENTRY_SEED` (Opis wymagań, Priorytetyzacja, Definicja procesu, Opis procesu with English translations) inserted once, when `form_entries` is first created.
- `app/interview_form.py` (new): `localized_description`, `list_entries`.
- Tests: new `tests/test_form_entries.py` (29 tests: seed and order, seed runs once, existing data survives a restart, rating CHECK, unique pair, foreign keys). Full suite at close: 727 passed.
