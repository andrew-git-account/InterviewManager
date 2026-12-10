# SP-010: Qualifications grouped by area with seniority checkboxes

**Priority**: Medium
**Status**: Done

## Description
Change how an admin manages an interviewer's qualifications (SP-003): instead of adding one (area, seniority) pair at a time, the admin picks an area and ticks one or more seniority levels with checkboxes, and each assigned area can be edited. Qualifications are shown grouped by area as "Area (Level, Level)".

## Acceptance Criteria
**Display**
- [x] Wherever an interviewer's qualifications are shown (Users list and the interviewer's edit page) they are grouped per area as `Area (Level, Level)`, for example `Java development (Senior, Junior)`; one entry per area.
- [x] Areas are sorted by name in the active language; levels inside the brackets follow the order of the seniority list (SP-002); all names are in the active language.
- [x] On the edit page each assigned area has an Edit button and a Remove button. Remove deletes all of this interviewer's levels for that area (and only that area) and shows a confirmation message.

**Add and edit form**
- [x] The edit page of an interviewer has one form with a select listing all areas and one checkbox for every seniority level (all levels are always displayed, none hidden).
- [x] The form shows the first area by default. Edit on an assigned area opens the page with that area selected in the select and exactly its current levels ticked (`?area=<area id>` on the edit page; an unknown or invalid value is ignored and the default is used).
- [x] Changing the selected area reloads the form for that area, so its current levels are ticked (a one-line JavaScript handler on the select; the page works without it, but then the ticks do not refresh).
- [x] The form heading says "Edit area qualifications" when the selected area has levels for this interviewer, otherwise "Add area qualifications".
- [x] Saving sets the interviewer's levels for the chosen area to exactly the ticked ones: ticked levels that are missing are added and unticked existing levels are removed. Levels of other areas are untouched. Saving without changes succeeds.
- [x] At least one level must be ticked; otherwise an error is shown, the stored levels are not changed (use Remove to delete an area), and the form keeps the selected area.
- [x] An unknown area id or level id is refused with the same error and nothing is changed.
- [x] When no areas or no seniority levels exist, the form is replaced by the existing message with links to those lists (SP-003).

**Unchanged behavior**
- [x] Qualifications remain (user, area, seniority) pairs in the database, so later stories (SP-005) can still search by pair; the previous per-pair add and remove actions are removed.
- [x] The rules of SP-003 and SP-002 still hold: any qualification blocks changing the role away from interviewer, deleting a user removes their qualifications, an area or seniority level used by a qualification cannot be deleted.
- [x] Only admin can use these actions (403 for other roles, login redirect when signed out), and only for interviewers (404 otherwise).
- [x] All text is available in EN and PL.

## Notes / Context
Builds on SP-003 and SP-002. Decisions taken with the product owner: levels are listed in seniority-list order; the form always shows all areas, and the areas and levels already assigned are pre-selected and pre-ticked.

## Implementation Notes
Completed 2026-12-10.

- `app/users.py`: qualifications shown grouped per area as "Area (Level, Level)"; the edit page has one form (area select plus a checkbox per level) that saves the exact set for that area, `?area=<id>` preselects it, and changing the select reloads the form.
- `app/templates/admin_user_form.html`, `admin_users.html`; styles.
- Tests: grouped display and save-as-exact-set cases in `tests/test_admin_users.py`.
