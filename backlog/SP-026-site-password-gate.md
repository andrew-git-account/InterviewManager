# SP-026: Site password gate

**Priority**: Medium
**Status**: Done

## Description
The deployed prototype (SP-025) is open to anyone with the link, and anyone can sign in as Admin. Put the whole site behind one shared password, with no accounts: a visitor who has not entered the password sees only a password page; after entering the correct one, every page, including the user-picker login, works exactly as before.

## Acceptance Criteria
- [x] The password is read from the environment variable `SITE_PASSWORD`. When it is unset or empty there is no gate and the application behaves as before (local development and the existing tests are unaffected). The password is not written in any committed file.
- [x] With `SITE_PASSWORD` set, a visitor without site access who requests any page (`/login`, `/admin`, `/hr`, `/interviews`, a JSON endpoint, anything else) gets the password page (a redirect to `/site-password` for a GET, preserving the local path to return to) and sees no application content.
- [x] The password page shows one password field and a submit button, has the EN | PL switcher, and all its text is available in EN and PL. A wrong password gives HTTP 401 with an inline error and grants nothing; an empty one counts as wrong.
- [x] A correct password grants site access in the signed session cookie (the same cookie, `SameSite=Lax`) and redirects to the page asked for, or to `/login` when none; only a local path is accepted as the target (no open redirect). The password is compared in constant time.
- [x] After site access is granted, the user-picker login, role pages, calendar endpoints and logout work as before; signing in and signing out keep site access (logout leads to the login page, not to the password page).
- [x] The static files and `/lang/<code>` stay reachable without site access, so the password page itself is styled and switchable; nothing else is.
- [x] The password page is added to `PAGES` in `tests/test_i18n.py`; tests cover: no gate when unset, gate on a sample of pages and JSON endpoints, wrong and empty password, correct password and redirect target, open-redirect refusal, access kept across login and logout, static and language switch reachable.
- [x] The setting is described in CLAUDE.md (Architecture and Deployment); ruff and the whole suite pass.
- [x] Deployed: `SITE_PASSWORD` set in App Settings of `interview-manager-app` (value never printed or committed), the story's code redeployed; on the live URL an anonymous visit shows the password page, the right password opens `/login` and the app as before. ShoppingTracker is not changed.

## Notes / Context
- This is a shared-secret gate, not OAuth and not Microsoft Entra; it controls who may see the prototype, not what they can do (anyone with the password can still pick any user, Admin included). Entra or IP restrictions remain the stronger options (discussed after SP-025).
- "Hardcoded" is read as one fixed password that the owner chooses, kept in an App Setting rather than in the repository, because the repository is on GitHub. Changing it is `az webapp config appsettings set` from PowerShell (not Git Bash, which rewrites values), no redeploy.
- Implementation sketch: a `before_request` hook in `app/auth.py` running before `load_current_user`/`require_login`, with its own public endpoints (the password page, `static`, `i18n.set_language`); the session key for site access must survive the `session.clear()` calls in login and logout.
- No attempt limit in this story: a single worker, a long random password is expected; rate limiting is a possible later story.

## Implementation Notes
Completed 2026-12-16.

- `app/config.py`: `SITE_PASSWORD` from the environment (unset or empty means no gate).
- `app/auth.py`: first `before_request` hook `require_site_access` (redirects to `/site-password`, keeps the local `next` path for GET); `SITE_PUBLIC_ENDPOINTS` (password page, language switch, static); `site_password` view (constant-time compare, 401 with inline error for wrong or empty, `i18n._safe_next` for the target); site access is a keyed hash of the password in the signed session cookie, so a password change revokes it; `clear_session()` replaces `session.clear()` in login, logout and the stale-user cleanup so access survives them.
- `app/templates/site_password.html`: the password page; EN and PL strings added to the catalogs (five new messages) and `.mo` recompiled.
- `tests/conftest.py`: the `app` fixture sets `SITE_PASSWORD` to `None`. New `tests/test_site_password.py` (32 tests) and an i18n test for the password page in both languages (4 cases). Nine deliberate breakages of the gate were all caught (one needed a stronger test first).
- `CLAUDE.md`: Architecture (auth) and Deployment sections describe the gate, the App Setting and how to change it.
- Azure: `SITE_PASSWORD` set as an App Setting of `interview-manager-app` from a random generated value (never committed or printed in a file) and the code deployed from the working tree. Live checks: anonymous pages redirect to the password page, static files stay open, a wrong or empty password gives 401, the right one opens `/login`, Admin sign-in and sign-out work and keep site access, `next=//evil.example` and `next=https://evil.example` fall back to `/`. ShoppingTracker not touched.
- Tests: 819 passed (783 before), ruff clean.

