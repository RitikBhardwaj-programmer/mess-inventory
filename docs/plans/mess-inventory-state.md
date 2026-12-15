# Mess Inventory: state

Last updated: 2026-12-15 (stage 1).

## Done
- `main`: spec, plan, ignore rules.
- `feature/scaffold` (not merged): Django skeleton with split settings, `/api/health/`, custom
  `accounts.User` with its first migration, empty `catalog`, `stock`, `reports` apps, Postgres
  compose file, Vite + React home page, CI workflow, README.

## In progress: stage 1 verification
Docker was not running and the user has to decide whether to start it (it also starts their
networking lab containers). **Not verified:**
- `docker compose up -d` gives a healthy database.
- `migrate` runs on it.
- The 5 database tests (`pytest -m django_db`): health 200, create user, superuser,
  case-insensitive login, case-insensitive unique email.
- The home page shows a healthy API and database through the Vite proxy.
- CI has not run: there is no GitHub repository yet.

Verified without a database: `manage.py check`, the migration is current, ruff, 5 backend tests,
frontend lint, 4 tests and build. The home page renders at desktop and 375 px width; with Django
down it shows "unreachable" (`runserver` exits when the database does not answer).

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
Run the unverified checks when Docker is up, then stage 2 (accounts and roles).
