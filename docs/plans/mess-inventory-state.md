# Mess Inventory: state

Last updated: 2026-12-15 (stage 1).

## Done
- `main`: spec, plan, ignore rules.
- `feature/scaffold` (not merged): Django skeleton with split settings, `/api/health/`, custom
  `accounts.User` with its first migration, empty `catalog`, `stock`, `reports` apps, Postgres
  compose file, Vite + React home page, CI workflow, README.

## Stage 1 verification (2026-12-15)
Passed: the compose database is healthy, `migrate`, no pending migrations, 10 backend tests,
ruff, frontend lint, 4 tests and build, and the home page shows API and database "ok" through
the Vite proxy. The page renders at desktop and 375 px width.

**Not verified:** CI has not run, because there is no GitHub repository yet.

Note: `runserver` exits when the database does not answer, so start the database first.

## In progress
Nothing.

## Decisions
- Ports: Django 8800, Vite 5173, Postgres 55440.
- `accounts.User` extends `AbstractUser` with no username; `role`, `mess` and
  `must_change_password` come in stage 2 as a new migration.
- DRF has no authentication class until stage 2 adds JWT; permissions default to logged-in only.
- `/api/health/` returns 503 `{"status": "error", "database": "unavailable"}` when the database
  is down.
- `@fontsource/poppins` added for the self-hosted font, as in College Helpdesk.
- All approved backend dependencies are already in `requirements*.txt`.

## Left for later stages
- Stage 2: JWT views, login rate limit, shared database cache.
- Stage 7: SPA catch-all, serving `frontend/dist`, `render.yaml`, a WSGI server (`gunicorn` is not
  in the approved dependency list, so it needs approval).

## Next step
Merge `feature/scaffold`, then stage 2 (accounts and roles).
