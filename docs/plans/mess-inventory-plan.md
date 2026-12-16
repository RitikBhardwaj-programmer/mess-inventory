# Mess Inventory: build plan v1

Spec: `docs/specs/mess-inventory-spec.md` (its acceptance criteria AC1–AC11 define "done").
Progress file: `docs/plans/mess-inventory-state.md` (each build session updates it after each step).

## 1. Goal
Build the v1 web app from the spec: Admin, Store Manager and Mess Manager track food stock from vendor → central store → 9–10 messes → daily consumption, with reports and CSV/Excel/PDF export. Then put a demo on a free host for the teachers.

## 2. Architecture
```
React SPA (Vite) ──HTTPS/JSON + JWT──▶ Django + DRF ──▶ PostgreSQL
                                          │
                                          └─ stock service (one module: all balance maths + all writes to the ledger)
```
- Same shape as College Helpdesk: Postgres in Docker for dev, Vite proxies `/api`, production serves the built React app through WhiteNoise from the same domain.
- No background jobs, no email in v1.

### Repo layout
```
backend/  config/ (settings base/dev/prod)  accounts/  catalog/  stock/  reports/
frontend/ src/ api/ auth/ pages/admin|store|mess/ components/
docker-compose.yml  render.yaml  README.md  docs/specs/  docs/plans/
```

### Django apps
- `accounts`: custom `User` (email login, `role` = ADMIN / STORE_MANAGER / MESS_MANAGER, `mess` FK, `must_change_password`). No self-registration: the Admin creates the ~12 accounts with a temporary password; the user must change it at first login. The Admin resets a forgotten password (no email in v1).
- `catalog`: `Unit` (+ `normalise_unit()` for the duplicate check), `Category`, `Item`, `Mess`, `Vendor`.
- `stock`: `StockMovement` (append-only) and `stock/services.py`, the only code that writes movements. It holds `receipt()`, `issue()`, `accept()`, `dispute()`, `resolve_cancel()`, `resolve_confirm()`, `resolve_loss()`, `return_stock()`, `consume()`, `waste()`, `adjust()`, `correct()`, `balance(item, location)`. Each write runs in `transaction.atomic()` with `select_for_update()` on the item row, so two writes for the same item cannot both pass the stock check.
- `stock/permissions.py`: role checks in one place; querysets filtered per role in `get_queryset()` (gives 404 for another mess's data, as in the helpdesk).
- `reports`: aggregate queries + exporters (`csv`, `openpyxl`, `reportlab`) that share one table-building function, so all three formats get the same numbers (AC9).

### Dependencies (approving this plan approves these)
Backend: `Django 5.x`, `djangorestframework`, `djangorestframework-simplejwt`, `psycopg[binary]`, `django-filter`, `whitenoise`, `python-dotenv`, `openpyxl`, `reportlab`; dev: `pytest`, `pytest-django`, `pytest-cov`, `factory-boy`, `ruff`.
Frontend: `react`, `react-router-dom`; dev: `vite`, `vitest`, `@testing-library/react`, `eslint`, `prettier`.

## 3. Reuse from College Helpdesk (`C:\Users\DELL\college-helpdesk`)
Copy and adapt, don't re-invent: split settings, JWT auth views and login rate limit, `get_queryset()` role filtering pattern, the NIT Srinagar styles (navy/white/green, self-hosted Poppins, contrast fixes), `render.yaml`, the SPA catch-all rule, and the gotchas in the vault note `Projects/College Helpdesk/Gotchas.md` (SPA catch-all for `/attachments/`-style paths, `NUM_PROXIES` on Render).

Detailed plans for the remaining stages, usable by any coding agent: [continue-v1.md](continue-v1.md)
(start here), [stage 5](stage-5-reports.md), [stage 6](stage-6-frontend.md), [stage 7](stage-7-hosting.md).
Where they differ from the short list below, the detailed plan is right.

## 4. Stages (each ends with its tests green and a commit on its own `feature/` branch)
1. **Scaffold**: git repo, Django project with split settings, `.env.example`, docker-compose Postgres (own host port, not 5432/5433), Vite React app with the NIT look, ruff/eslint, GitHub Actions CI (lint + tests).
2. **Accounts + roles**: custom User, Admin-created accounts, forced password change, JWT login/refresh/logout, login rate limit, one active Store Manager rule, one active Mess Manager per mess rule. Tests: AC10 basis, AC6 basis.
3. **Catalog**: Units (normalised duplicate check, edit rules), Categories, Items (incl. create-from-receipt endpoint), Messes, Vendors, active/inactive. Tests: AC1.
4. **Stock ledger core** (the risky stage): `StockMovement`, the stock service, every flow in spec §6, dispute resolution (three outcomes, "Resolve as loss" in one transaction), Correct = reversal + new row, date rules, row locks. Tests: AC2–AC6, AC8, AC11, plus a concurrency test (two threads issue the last stock).
5. **Reports + export**: admin dashboard data, issue / consumption / item-ledger / losses reports, filters, CSV + Excel + PDF with the header block from spec §7. Tests: AC7, AC9 (`manage.py seed_demo` data set).
6. **Frontend**: login + password change, Admin (dashboard, masters, users, disputes, reports), Store Manager (receipt with "new item" inline, issue, returns, wastage, stock), Mess Manager (pending issues, daily consumption form, stock, return, wastage). Vitest for forms; manual browser check of all three roles.
7. **Demo deploy**: Render free web service + Neon free PostgreSQL (Render allows one free database per workspace, and College Helpdesk uses it), `seed_demo` with 10 messes and realistic items, `check --deploy` clean, README (setup, demo logins, limits). Browser walkthrough of the live demo.

## 5. Routing card
| Phase | Agent | Model | Effort | Why |
|---|---|---|---|---|
| Spec + plan (this) | main session | opus | high | design errors fail quietly |
| Stage 2 roles + stage 4 ledger | new session per stage | opus | high | wrong balances or leaked mess data look right; quiet failures |
| Stages 3, 5, 6 | Antigravity writes the code (`agy -p`, headless) | gemini-4-hydrogen | xhigh | clear plan, loud failures; uses Google quota (user request, 2026-12-15) |
| Check of stages 3, 5, 6 | main session | this session | current | runs migrations and tests, reads the diff, sends fixes back, commits |
| Stages 1, 7 | new session per stage, from this plan | sonnet | medium | setup and deploy need commands and secrets |
| Review after stage 4 (covers 2–4) | subagent | opus | high | ledger maths + access control need strong independent eyes |
| Second-opinion review of stage 4 | Codex `codex exec -s read-only` | n/a | — | cheap extra check on the riskiest diff, uses ChatGPT quota |
| Browser walkthrough (stage 6 and live demo) | Antigravity browser agent via `agent-handoff` | n/a | — | clicks through all three roles; easy to verify |

Codex handoffs: stage 4 security + ledger review (CLI installed).
Antigravity handoffs: code for stages 3, 5 and 6; browser walkthroughs for stages 6 and 7 (agy CLI installed). It does not write the ledger (stage 4).
Switch needed: stages 2 and 4 in a new session (opus/high), stages 1 and 7 in a new session (sonnet/medium), stages 3, 5 and 6 through `.handoff/` briefs; state in `docs/plans/mess-inventory-state.md`.

## 6. Verification
- Per stage: `pytest --cov` (backend), `npm run test` + `npm run lint` (frontend), `ruff check`.
- AC tests are named after the AC (e.g. `test_ac6_mess_manager_cannot_read_other_mess`).
- Ledger invariant test: after any random sequence of valid operations, the balance from `balance()` equals a from-scratch sum of the ledger, and no balance is negative.
- Final: `pytest --cov=stock --cov=catalog --cov=accounts --cov-fail-under=85`; prod `check --deploy`; read the full diff; independent review.

## 7. Risks
- **Wrong balances** (the worst bug class): all writes go through one service; invariant + concurrency tests; review at stage 4.
- **Data leak between messes**: per-role querysets + AC6 tests.
- **Adoption**: if consumption is not entered daily, reports go stale. The dashboard flags messes with no entry yesterday; the consumption form must take under 2 minutes.
- **Free host limits**: the app sleeps after 15 minutes without visitors; the Neon free database has 1 GB. Demo data only.
- **Real use** needs teacher / hostel office approval first.

## 8. Assumptions
- Accounts are created by the Admin (no self-sign-up), because there are only ~12 users.
- The project folder is `C:\Users\DELL\nit-srinagar\mess-inventory`, with a new private GitHub repo (created at stage 1 after you confirm).
- Push over the phone hotspot, because the college network blocks github.com.
