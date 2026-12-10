# SP-008: User-picker login and role-based access

**Priority**: High
**Status**: Done

## Description
Provide a login page where a visitor picks an existing user from a list (no password in this version), a logout, and access control by role (admin, interviewer, hr).

## Acceptance Criteria
- [x] A visitor who is not signed in and opens any page other than the login page is redirected to the login page.
- [x] The login page lists all users with their name and role; the EN | PL switcher (SP-007) is also shown on it.
- [x] Selecting a user signs the visitor in and redirects to the home page of that user's role: `/admin`, `/interviewer` or `/hr`.
- [x] Each role home page exists as a placeholder showing the signed-in user's name and role, plus a navigation area that later stories extend.
- [x] A signed-in user who opens a page of another role gets an HTTP 403 page with a translated message.
- [x] A Logout button is shown on every page for a signed-in user; clicking it clears the selection and redirects to the login page, where the previous user is no longer signed in.
- [x] The signed-in user is kept in the server-side session; the session cannot be set by editing a client-supplied user id.
- [x] Automated tests cover: redirect when signed out, sign-in per role, 403 for wrong role, and logout.
- [x] All text is available in EN and PL.

## Notes / Context
Depends on SP-001 and SP-007. No passwords in v1. Users are created by the admin (SP-003); until then only the seeded "Admin" exists.

## Implementation Notes
Completed 2026-12-10.

- `app/auth.py`: no passwords; `POST /login` stores only `user_id` in the signed session, `POST /logout` clears it; `before_request` hooks load `g.user` and redirect signed-out visitors to `/login`; `role_required` gives a translated 403 page.
- Templates `login.html`, `403.html`, `role_home.html` and role home pages for admin, interviewer and HR; `app/config.py` secret key handling.
- Tests: `tests/test_auth.py` (25 test functions); `tests/conftest.py` gains `make_user` and `sign_in`.
