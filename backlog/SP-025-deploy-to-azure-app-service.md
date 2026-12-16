# SP-025: Deploy the application to Azure App Service

**Priority**: High
**Status**: In Testing

## Description
Deploy InterviewManager to Azure App Service (Linux, Python 3.13) so the prototype can be opened from the Internet, in the way ShoppingTracker was deployed (its SP-011): a new web app in the existing resource group and region, using the existing App Service plan, gunicorn as the WSGI server, secrets in App Settings, and a ZIP deploy built with the classic Kudu path. The SQLite database is kept on App Service's persistent `/home` storage so it survives restarts and redeployments. This needs three small changes to the application (a configurable database path, gunicorn, a startup command) and the Azure resources and settings.

## Acceptance Criteria
- [x] The database file location can be set with the environment variable `INTERVIEW_DATABASE`; when it is not set the location is unchanged (`instance/interviews.sqlite`), tests that pass `DATABASE` in `test_config` still win, and the folder of the file is created when missing. Tests cover the default, the variable and the precedence; CLAUDE.md describes the setting.
- [x] `gunicorn` is added to `requirements.txt` (pinned) and a `startup.txt` holds the launch command with one worker (SQLite and the write-locked transactions need a single process) and a few threads, for the factory `app:create_app()`. The deployed zip contains no `.env`, `.venv`, `instance/` or other local data.
- [x] A new web app (a name that is free globally, for example `interview-manager-app`) exists in the resource group `shopping-tracker-rg` on the plan `shopping-tracker-plan` (Linux, Python 3.13, Switzerland North), HTTPS only. If the shared F1 plan cannot host it, a new F1 plan in the same region is created instead and the reason is recorded.
- [x] App Settings hold `SECRET_KEY` (a newly generated random value, never printed or committed), `INTERVIEW_TIMEZONE`, `INTERVIEW_DATABASE=/home/data/interviews.sqlite` and `SCM_DO_BUILD_DURING_DEPLOYMENT=true`; the startup command is stored with its quotes intact (set through `az rest`, as ShoppingTracker found).
- [x] The code is deployed with `git archive` and `az webapp deployment source config-zip` (not `az webapp deploy --type zip`); the dependency build runs and the site starts.
- [x] The public HTTPS URL redirects an unauthenticated visitor to `/login`, the language switcher works, and signing in as the seeded Admin works.
- [x] Data survives: a test area created through the admin pages is still there after `az webapp restart` and after a redeploy; the test data is removed afterwards. The database file is on `/home`, not on the ephemeral disk.
- [x] The deployment is described in CLAUDE.md (resources, settings, the exact redeploy commands, the pitfalls from ShoppingTracker that apply). Ruff and the whole test suite pass, and the existing ShoppingTracker app is not changed or restarted by this work.

## Notes / Context
Reference: `C:\Users\abihun\Projects\ShoppingTracker\backlog\done\SP-011-deploy-application-to-azure.md` and its `sdlc-deploy` skill. Known pitfalls there: unregistered resource providers (already registered in this subscription), the F1 free-tier capacity per region, OneDeploy skipping the build, and PowerShell removing the quotes around `"app:create_app()"`.
Out of scope and recorded as a risk: the application has no real login (anyone can pick any user, including Admin), so the deployed URL is open; restricting access (App Service Authentication with Microsoft Entra, or IP restrictions) is a separate story. F1 sleeps when idle and shares the plan's quotas with ShoppingTracker. SQLite on an SMB share (Azure Files) is avoided because file locking is unreliable there. Creating the resources costs nothing on F1 but is outward-facing, so each step that creates or changes something in Azure is confirmed with the user first.

## Implementation Notes
_Filled in when the work is done, before moving to backlog/done/._
