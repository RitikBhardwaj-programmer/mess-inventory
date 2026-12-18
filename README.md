# NIT Srinagar Mess Inventory

Tracks food stock from the vendor to the central store, the hostel messes and daily consumption.
Django + DRF + PostgreSQL + React (Vite).

- Spec: [docs/specs/mess-inventory-spec.md](docs/specs/mess-inventory-spec.md)
- Plan: [docs/plans/mess-inventory-plan.md](docs/plans/mess-inventory-plan.md)
- What is left, the hosting: [docs/plans/stage-7-hosting.md](docs/plans/stage-7-hosting.md)
- Progress: [docs/plans/mess-inventory-state.md](docs/plans/mess-inventory-state.md)

This is stage 7 (demo-deploy ready): login, the three roles, the APIs for users, catalog, stock
and reports, all React screens, `seed_demo`, and Render + Neon deployment config.

## Requirements

Python 3.12, Node.js 24, Docker Desktop.

## Setup (Windows PowerShell, from the repository root)

Create `.env`, then fill in `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD`:

```powershell
Copy-Item .env.example .env
```

```powershell
py -3.12 -c "import secrets; print(secrets.token_urlsafe(50))"
```

Start the database (port 55440, bound to localhost):

```powershell
docker compose up -d --wait
```

Install and start the backend:

```powershell
py -3.12 -m venv backend\.venv
```

```powershell
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
```

```powershell
backend\.venv\Scripts\python.exe backend\manage.py migrate
```

Create the first Admin. The command asks for an email, which must end in `@nitsri.ac.in`
(`ALLOWED_EMAIL_DOMAIN` in `.env`), and a password:

```powershell
backend\.venv\Scripts\python.exe backend\manage.py createsuperuser
```

```powershell
backend\.venv\Scripts\python.exe backend\manage.py runserver 8800
```

In a second terminal, install and start the frontend:

```powershell
npm --prefix frontend ci
```

```powershell
npm --prefix frontend run dev
```

Open <http://localhost:5173> and log in as the Admin. <http://127.0.0.1:8800/api/health/> shows
the API and database status.

## Accounts

There is no sign-up. The Admin creates each account through `/api/users/`, and the answer shows a
temporary password once. The user must replace it before they can do anything else.

| Role | Limit |
| --- | --- |
| `ADMIN` | At least one active |
| `STORE_MANAGER` | One active |
| `MESS_MANAGER` | One active per mess, and always exactly one mess |

Users are never deleted. To replace a manager, deactivate the old account, then create or
reactivate the new one. Five wrong passwords for one email from one address block the login for
15 minutes.

## Stock

Every change of stock is a row in a ledger (`stock_stockmovement`). Balances are computed from the
rows and never stored. Rows cannot be edited or deleted: the API has no endpoint for it and a
database trigger refuses it. The one exception is the status of an issue or a return. A correction
adds a reversal and a new row. Write the ledger only through `backend/stock/services.py`. The
endpoints and their roles are in
[docs/plans/mess-inventory-state.md](docs/plans/mess-inventory-state.md).

## Demo data (`seed_demo`)

To populate an empty database with 10 demo messes, 4 vendors, 28 items across all categories,
demo user accounts (`demo.admin@`, `demo.store@`, `demo.mess1@`..`demo.mess10@`) and 7 days of
movements, set `DEMO_DATA=true` and the three password variables (`DEMO_ADMIN_PASSWORD`,
`DEMO_STORE_PASSWORD`, `DEMO_MESS_PASSWORD`) in `.env` (or the shell), then run:

```powershell
backend\.venv\Scripts\python.exe backend\manage.py seed_demo
```

Never set `DEMO_DATA=true` on a production or real database. The command refuses to run without
`DEMO_DATA=true` and does nothing if any stock movement already exists.

## Screens

- **Admin (`/admin`)**: Dashboard (low stock, disputes, pending handovers, messes missing yesterday's
  consumption, store stock), Disputes (`/admin/disputes`), History (`/admin/history`), Reports
  with CSV/Excel/PDF downloads (`/admin/reports/:report`), Items, Categories, Units, Messes,
  Vendors, Users. The Admin makes no stock entries; it cancels, resolves and corrects them.
- **Store Manager (`/store`)**: Home (pending returns, low stock), Record receipt with an optional
  vendor bill or challan (`/store/receipts/new`), Issue to a mess (`/store/issues/new`), Returns
  (`/store/returns`), Wastage, Adjustment, Store stock, History, Reports (issues, store ledger,
  store losses), Items and Units (read-only).
- **Mess Manager (`/mess`)**: Home (pending issues with Accept/Accept all/Dispute, today's
  consumption reminder, mess stock), Daily consumption (`/mess/consumption`), Return stock,
  Wastage, Mess stock, History, Reports (own mess only).

## Known limits

- PDF exports use ReportLab's built-in `Helvetica` font, which does not include Hindi/Devanagari
  letters. Characters outside `cp1252` are replaced with `?` in PDFs; CSV and Excel exports keep
  full UTF-8 text.

## Demo deploy

Hosted on Render free tier (`render.yaml`) with Neon Free PostgreSQL 16 (demo data only).

### Steps

1. **Neon:** Create project `mess-inventory-demo` (PostgreSQL 16, Singapore). Under **Connect**,
   turn connection pooling **off** and copy the direct host, database, user, and password.
2. **GitHub:** Create a **private** repository and push `main` (verify `git log --all --oneline -- .env` prints nothing first), then wait for green CI.
3. **Render:** Choose **New → Blueprint** on the private repository, and enter the `sync: false`
   secrets (`POSTGRES_HOST`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, and three
   distinct 14+ character passwords for `DEMO_ADMIN_PASSWORD`, `DEMO_STORE_PASSWORD`,
   `DEMO_MESS_PASSWORD`).
4. **Verify `NUM_PROXIES`:** Open the live site, read `xff="..."` in the Render access log, and
   count entries from the right to your public IP (default `"3"`). Run the live checks in
   [docs/plans/stage-7-hosting.md](docs/plans/stage-7-hosting.md).

### Limits

- Demo data only (`DEMO_DATA=true`); never connect this service to real hostel data.
- Render free services sleep after 15 minutes of inactivity (~1 minute cold start).
- Demo dates are anchored to the first boot; after one day, "no consumption yesterday" lists all
  messes.

### Update and roll back

- **Update:** Merge changes to `main` and push; Render auto-deploys after build, runs `migrate`,
  `seed_demo` (no-op once seeded), and starts `gunicorn`.
- **Roll back:** In Render **Events**, click **Rollback** on the last good deploy. Before any
  deploy that adds a database migration, create a Neon branch so the database can be restored too.

## Checks

Backend (the database must be running):

```powershell
cd backend; .venv\Scripts\python.exe -m pytest --cov; .venv\Scripts\ruff.exe check .; .venv\Scripts\ruff.exe format --check .
```

Frontend:

```powershell
cd frontend; npm run lint; npm run test; npm run build
```

## Ports

| Service | Port | Note |
| --- | --- | --- |
| Vite | 5173 | |
| Django | 8800 | Windows often reserves the ranges around 8000 |
| PostgreSQL | 55440 | 5432 and 5433 are taken on the development PC |

If a server fails with "permission denied", check the ranges Windows has reserved:

```powershell
netsh interface ipv4 show excludedportrange protocol=tcp
```
