# Mess Inventory: state

Last updated: 2026-12-15 (stage 3).

## Done
- Stage 1, on `main`: spec, plan, Django skeleton with split settings, `/api/health/`, Postgres
  compose file, Vite + React, CI workflow, README.
- Stage 2, on `feature/accounts` (not merged): roles, sessions, login limit, user management API,
  login and change password pages, one placeholder home page per role.
- Stage 3, on `feature/catalog` (cut from `feature/accounts`, not merged): API for units,
  categories, items, messes and vendors, default units and categories, audit log
  (`CatalogEvent`). Antigravity wrote the code; Claude tested, reviewed and corrected it.

## Stage 3 verification (2026-12-15)
Passed: 263 backend tests (99% coverage), ruff, no missing migrations, and the upgrade of the local
database from stage 2. The frontend did not change, so its tests were not run again.

Acceptance criteria: AC1 is met for the API, except the receipt form (stages 4 and 6). AC6 is met
for messes. AC10 is met for every catalog endpoint.

## Stage 2 verification (2026-12-15)
Passed:
- 143 backend tests (99% coverage), ruff, no missing migrations.
- Migrations on an empty database, and from the stage 1 state with and without users.
- Frontend lint, 29 tests, build.
- In a browser through the Vite proxy: login with a wrong and a right password, forced password
  change, the home page of each role, another role's page, logout, logout with the API down. The
  change password page at 375 px width.

**Not verified:** CI has not run, because there is no GitHub repository yet. The independent
security review comes after stage 4 and covers stages 2 to 4.

Note: `runserver` exits when the database does not answer, so start the database first.

## Acceptance criteria touched by stage 2
- AC10 (only the right role reaches an endpoint): met for the user API. Every later stage sets the
  role classes on its own endpoints and tests them.
- AC6 (a Mess Manager sees only their own mess): the helper `limit_to_own_mess` exists and is
  tested on users. Stages 3 to 5 must use it for mess data.

## In progress
Stage 4 (stock ledger, backend) on `feature/ledger`. The model, triggers, service, API and the two
catalog checks exist. Tests exist for AC2 to AC4. Still to do: tests for AC5, AC6, AC8, AC10, AC11,
constraints, concurrency and the invariant; then README, this file, full checks.

## Decisions
- Ports: Django 8800, Vite 5173, Postgres 55440.
- `/api/health/` returns 503 `{"status": "error", "database": "unavailable"}` when the database
  is down.
- `@fontsource/poppins` added for the self-hosted font, as in College Helpdesk.
- The role rules are database constraints. `accounts/services.py` turns them into 400 answers.
- `User.session_version` is in every token. Deactivation, reset and password change raise it, so
  all old tokens stop at once, access tokens too.
- Logout ends the refresh token only. An access token that somebody copied before lives for at
  most 15 minutes, as in College Helpdesk.
- The forced password change is in the default authentication class. A view opts out with
  `allow_temporary_password = True`.
- An email cannot change after creation. An Admin changes their own password on the change password
  page, not with the reset endpoint.
- A role change must send `mess` too: `null` for a role without a mess.
- The stage 2 migration makes stage 1 superusers Admins and deactivates all other old accounts.
- The frontend keeps the access token in memory only. If logout does not reach the server, the page
  says that the user is still logged in.
- `UnitKey` holds the normalised code and name of each unit. Its unique constraint is the duplicate
  check, so two requests at once cannot both win. Write units through `catalog/services.py` only.
- Category, item, mess and vendor names are unique, ignoring case.
- Admin and Store Manager can both edit items (user decision, 2026-12-15).
- A Mess Manager cannot be activated while their mess is inactive.
- `manage.py makemigrations` fails while a hand-written migration depends on one that does not
  exist yet. Generate the schema migration first, then write the data migration.

## Known limit
Each refresh replaces the cookie and ends the old refresh token. If two tabs refresh at the same
moment (for example when the browser restores its tabs), one can fail and the user must log in
again. College Helpdesk has the same limit.

## Left for later stages
- Stage 4: an item's unit cannot change after its first movement, and a unit's `allows_decimal`
  cannot go from yes to no while decimal quantities exist. Neither check exists yet.
- Stage 7: SPA catch-all, serving `frontend/dist`, `render.yaml`, a WSGI server (`gunicorn` is not
  in the approved dependency list, so it needs approval). Set `NUM_PROXIES` on Render from a
  real request with a known address, not by assumption: the College Helpdesk demo saw 3 entries in
  `X-Forwarded-For` there (visitor, Cloudflare, Render), so 1 is likely wrong and 3 likely right.

## Next step
Merge `feature/accounts` and `feature/catalog`, then stage 4 (stock ledger).
