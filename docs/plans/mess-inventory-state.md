# Mess Inventory: state

Last updated: 2026-12-17 (v1 demo is live at https://mess-inventory.onrender.com).

## Done
- Stage 1, on `main`: spec, plan, Django skeleton with split settings, `/api/health/`, Postgres
  compose file, Vite + React, CI workflow, README.
- Stage 2, on `main`: roles, sessions, login limit, user management API,
  login and change password pages, one placeholder home page per role.
- Stage 3, on `main`: API for units,
  categories, items, messes and vendors, default units and categories, audit log
  (`CatalogEvent`). Antigravity wrote the code; Claude tested, reviewed and corrected it.
- Stage 4, on `main`: the stock ledger, its service and API, and the two
  catalog checks that stage 3 left open (merged from `feature/ledger`).
- Stage 5, on `main`: Admin dashboard API, five report endpoints with CSV, Excel and PDF
  exports, and `manage.py seed_demo` (merged from `feature/reports`, after Codex review fix).
- Stage 6, on `main`: shared API/date/quantity/error helpers, navigation, Admin master data
  and users, Store Manager screens, Mess Manager screens, Admin dashboard, disputes, entries,
  and reports with authenticated file downloads (merged from `feature/frontend`).
- Stage 7 code, on `main`: `gunicorn>=27.0,<28.0` in `requirements.txt`, `FRONTEND_DIST`
  and optional `POSTGRES_SSLMODE` in `base.py`, Render `prod.py` (`RENDER_EXTERNAL_HOSTNAME`,
  `RENDER_EXTERNAL_URL`, `WHITENOISE_ROOT`, `connect_timeout=10`), SPA `spa()` catch-all route,
  `render.yaml`, `.env.example`, `README.md`, and `config/tests/test_prod.py`. The start steps
  were run on Linux in Docker with an empty database.
- Review fixes, on `main`: `useAction` owns the request ID and the row errors of a form,
  `useApiGet(path, { allPages: true })` reads a complete list, and `LoadState` shows field errors.
- Stage 7 live, 2026-12-17: private repo `RitikBhardwaj-programmer/mess-inventory`, first CI green
  (595 backend, 59 frontend). Render free web service `mess-inventory` (Blueprint from
  `render.yaml`, Singapore) with Neon project `mess-inventory-demo` (PostgreSQL 16, Singapore,
  direct host, no pooler). Every push to `main` redeploys.
- Live checks: `/api/health/` ok with database; `http://` gives 301 to `https://`; deep-link reload
  returns the app; unknown API path gives JSON 404; HSTS, `nosniff`, `X-Frame-Options: DENY`; login
  without the CSRF header gives 403. The user logged in as all three roles.
- `NUM_PROXIES=3` is proven: a request from a known address logged
  `xff="<client>, <Cloudflare 104.22.x>, <Render 10.x>"`, so the client is third from the right.
- Gotcha: `seed_demo` runs Django's password validators, so a weak `DEMO_*_PASSWORD` (for example
  all digits) stops the start. Change it in Render → Environment and redeploy.

## Stock API (stage 4)
All paths start with `/api/stock/`. A = Admin, S = Store Manager, M = Mess Manager. A wrong role
gets 403; a row or mess that the user cannot see gives 404.

| Method and path | Roles | Body, besides the common fields |
| --- | --- | --- |
| POST `receipts/` | S, A | `vendor`, `invoice_no`, rows |
| POST `issues/` | S, A | `mess`, rows |
| POST `returns/` | M, A | `mess` (A must send it), rows |
| POST `consumption/` | M, A | `mess` (A must send it), rows |
| POST `wastage/` | S (store), M (own mess), A | `mess` (A must send it, null = store), rows with `reason` |
| POST `adjustments/` | S (store), A | as wastage, rows also with `direction` (`INCREASE`, `DECREASE`) |
| POST `issues/<id>/accept/` | M | `note` optional |
| POST `issues/<id>/dispute/` | M | `note` |
| POST `issues/<id>/cancel/` (pending) | S, A | `note` optional |
| POST `issues/<id>/resolve-cancel/`, `resolve-confirm/` | A | `note` |
| POST `issues/<id>/resolve-loss/` | A | `request_id`, `received_quantity` (0 = nothing arrived), `note` |
| POST `returns/<id>/accept/` | S | `note` optional |
| POST `returns/<id>/dispute/` | S | `note` |
| POST `returns/<id>/cancel/` (pending) | M, A | `note` optional |
| POST `returns/<id>/resolve-cancel/`, `resolve-confirm/` | A | `note` |
| GET `movements/` | all | 50 per page; filters `type`, `status` (both repeatable), `item`, `category`, `mess`, `vendor`, `date_from`, `date_to` |
| GET `movements/<id>/` | all | |
| POST `movements/<id>/correct/` | by row, see Decisions | `request_id`, `reason`, `note`, `replacement` (changed fields, or null to only reverse) |
| GET `balances/store/` | S, A | filters `in_stock=true`, `category` |
| GET `balances/messes/<id>/` | M (own), A | as above |

- Common fields of a new entry: `request_id` (a UUID that the client makes once per form), `date`,
  `note`, `rows` (1 to 200 of `{"item", "quantity"}`).
- New entries, `resolve-loss` and `correct` answer 201 with `{"movements": [...]}`. The same
  `request_id` with the same content answers 200 with the first rows. With other content it is 400.
  The mess of the user is part of the content: a repeat after a move to another mess is 400.
- `correct` checks the role (403) and the fields in `replacement` (400) before it looks up any id.
- `correct` on an accepted issue or return (A only): the second row in `movements` is `ACCEPTED` if
  item and mess stay the same, else `PENDING`. An accepted one has one event: `from_status` is
  empty, the actor is the Admin, and `note` is "Accepted by the Admin's correction of entry #<id>:
  <reason>". A balance below zero is 400 with `{"detail": "This would leave Rice in Mess A at
  -0.5 kg."}`.
- An error in a row is `{"rows": {"<index>": {"<field>": ["..."]}}}`.
- For the reports, use `stock.services.effect_on(location)`: it is the one definition of what a
  row does to a balance. `balances(location)` gives all items at once.

## Reports API (stage 5)
All paths start with `/api/reports/` and require `ADMIN` (other roles get 403; anonymous gets 401).

| Method and path | Query parameters | Notes |
| --- | --- | --- |
| GET `dashboard/` | none | Store stock, low stock count, pending/disputed queues, messes missing yesterday's consumption |
| GET `issues/` | `date_from`, `date_to`, `mess`, `item`, `category`, `export` | Pending + accepted issues in force; note counts disputed issues in force |
| GET `consumption/` | `date_from`, `date_to`, `mess`, `item`, `category`, `export` | `CONSUME` rows in force, item × mess matrix |
| GET `issued-vs-consumed/` | `date_from`, `date_to`, `mess`, `item`, `category`, `export` | Per mess + item: `issued`, `returned`, `consumed`, `wasted`, `difference` |
| GET `item-ledger/` | `date_from`, `date_to`, `item` (req), `location` (req: `store` or mess id), `export` | Opening balance, rows with non-zero `effect_on(location)`, closing balance, `has_negative_day` |
| GET `losses/` | `date_from`, `date_to`, `location`, `item`, `category`, `export` | Two sections: totals by normalised reason + item, then all `WASTE` rows |

- `date_from` and `date_to` are required on all five report endpoints; `date_from > date_to` or range `> 366` days returns 400.
- `export=csv|xlsx|pdf` downloads a file (`Cache-Control: no-store`, `Content-Disposition: attachment; filename="<slug>_<date_from>_<date_to>.<ext>"`). Any other value returns 400.
- Report JSON shape:
  `{"title", "date_from", "date_to", "filters": [{"label", "value"}], "notes": [...], "sections": [{"title", "columns": [{"key", "label", "kind"}], "rows": [{...}]}]}`
  (`item-ledger/` also includes `"has_negative_day": true|false`). `kind` is `"text"`, `"date"` (`YYYY-MM-DD` or `null`), or `"quantity"` (3-decimal string or `null`).
- Dashboard JSON shape:
  `{"store_stock": [{"item", "item_name", "unit_code", "balance", "reorder_level", "is_low"}], "low_stock_count", "pending_issues": {"count", "oldest": [...]}, "disputed": {"count", "oldest": [...]}, "pending_returns": {"count", "oldest": [...]}, "messes_without_consumption_yesterday": [{"id", "name"}]}`.

## Stage 7 verification (2026-12-16)
Passed (with `frontend/dist` built): 595 backend tests (99% coverage), `ruff check .`,
`ruff format --check .`, `makemigrations --check --dry-run`, and 53 frontend tests + lint + build.
`config/tests/test_prod.py` verifies SPA serving, unknown `/api/` JSON 404s, WhiteNoise asset
serving, `prod.py` settings, optional `POSTGRES_SSLMODE`, and `manage.py check --deploy`
(only intended warnings `security.W005` and `security.W021`).

**Not verified:** `gunicorn` start command on Linux (Windows dev environment), live GitHub CI,
Neon Postgres connection, and live Render `NUM_PROXIES` / HTTPS checks (part 3 & 4 of stage 7).

## Stage 6 verification (2026-12-16)
Passed: frontend ESLint + Prettier (`npm run lint`), 53 Vitest unit/component tests (`npm run test`),
production Vite build (`npm run build`), and full browser walkthrough on `http://localhost:5173`
with seeded demo data (Store Manager unit + inline New item receipt + issue, Mess Manager 1
accept/dispute/375 px mobile consumption/correction with zero overflow, Mess Manager 2 AC6 404
on Mess 1 entry, Admin dashboard/resolve-loss/all 5 reports + CSV/Excel/PDF downloads, AC10 role
redirects, zero console errors). Backend did not change in stage 6.

Acceptance criteria: AC1, AC5, AC6, AC10 and AC11 are verified in the browser.

**Not verified:** CI (no GitHub repository yet) and Render demo deployment (stage 7).

## Stage 5 verification (2026-12-16)
Passed: 579 backend tests (99% coverage), `ruff check .`, `ruff format --check .`, and
`makemigrations --check --dry-run`. Inspected a generated Excel workbook
(`sample-issue-report.xlsx`) and a 4-page landscape PDF (`sample-issue-report.pdf`) with repeating
table headers, page footers, and sign-off lines.

Acceptance criteria: AC7, AC9 and AC10 (for reports) are met.

**Not verified:** reports and exports triggered from the browser UI (stage 6), `seed_demo` on a live Render database (stage 7), and CI (no GitHub repository yet).

## Stage 4 verification (2026-12-16)
Passed: 485 backend tests (99% coverage), ruff, no missing migrations, and the migration of the
local database. 21 deliberate breakages of the stock and catalog code (locks, balance rules, date
rules, access rules) each made a test fail. The frontend did not change, so its tests were not run
again.

Acceptance criteria, for the API: AC2, AC3, AC4, AC5, AC8 and AC11 are met. AC6 and AC10 are met for
every stock endpoint; stage 5 must hold them for the reports, and stage 6 for the screens. AC1 still
needs the receipt form (stage 6). AC7 and AC9 belong to stage 5.

**Not verified:** the API from a browser (no screens yet), speed with a large ledger, and CI (no
GitHub repository yet).

## Independent review of stages 2 to 4 (2026-12-16)
Fixed on `feature/ledger`, each with a test that failed before the fix:

| Finding | Fix |
| --- | --- |
| M1 Look-alike letters in an email went around the login limit | Non-ASCII emails are refused (400) at login and for new accounts |
| M2 Deadlock (500) between a user change and another write | `lock_user` locks with `no_key=True`; users are in the lock order |
| M3 An active Mess Manager on an inactive mess | Create, move and activate lock the mess and check it again |
| L1 A repeated UUID showed rows of the old mess | The location is part of the compared content |
| L2 `1e999` as an id gave 500, and 3.9 was read as 3 | `config.fields.IdField` |
| L3 Deeply nested JSON gave 500 | `config.parsers.SafeJSONParser` |
| L4 A unit with a too long normalised key gave 500 | Length check on the key in `catalog/services.py` |
| L5 A correction showed whether an id exists | Role and field checks before the id lookup |

Test gaps closed:
- Two-connection tests: an issue or receipt against switching off the mess or vendor, and a new,
  moved or activated manager against switching off the mess. Each lock and check was removed once
  (10 removals), and each time the matching tests failed.
- The random ledger test now also corrects the item, mess, date and direction.

Passed after the fixes: 531 backend tests (99% coverage), ruff, no missing migrations.

**M4, decided by the user on 2026-12-16 and built:** the Admin's correction of an accepted issue
counts at once. Before, the replacement started as pending, so 40 accepted with 1 eaten could not
become 39. The same rule applies to returns, because they had the same problem. The exact rule is in
Decisions. Migration `stock.0003` extends the trigger. 10 deliberate breakages of the new rule (6 in
the trigger, 4 in the service) each made a test fail. The row lock inside the trigger has no test:
it matters only for two direct inserts that skip the service.

Passed after M4: 561 backend tests (99% coverage), ruff, no missing migrations, 0003 forward and back
on the test database, and forward on the local database.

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
Nothing.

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
- The API reads JSON bodies only (415 for a form). Use `IdField` for every foreign key input: it
  takes an integer or a string of digits.
- An email cannot change after creation. An Admin changes their own password on the change password
  page, not with the reset endpoint.
- A role change must send `mess` too: `null` for a role without a mess.
- The stage 2 migration makes stage 1 superusers Admins and deactivates all other old accounts.
- The frontend keeps the access token in memory only. If logout does not reach the server, the page
  says that the user is still logged in.
- `UnitKey` holds the normalised code and name of each unit. Its unique constraint is the duplicate
  check, so two requests at once cannot both win. Write units through `catalog/services.py` only.
- Category, item, mess and vendor names are unique, ignoring case.
- ~~Admin and Store Manager can both edit items (user decision, 2026-12-15).~~ Replaced on
  2026-12-18: only the Admin adds and edits units and items (teachers' review).
- A Mess Manager cannot be activated while their mess is inactive.
- `manage.py makemigrations` fails while a hand-written migration depends on one that does not
  exist yet. Generate the schema migration first, then write the data migration.
- Stage 4, the ledger:
  - A database trigger refuses every change of a movement except the allowed status steps. Tests
    and `seed_demo` can empty the table only with TRUNCATE (`manage.py flush`).
  - Every stock write locks in this order: request UUID, mess or vendor, items by id, movement,
    units by id. A user change locks the active Admins by id, then the user, then the mess. New
    code must keep both. Lock users, messes and vendors with `no_key=True`: a plain lock also
    blocks the foreign key checks of other writes, and that can end in a deadlock.
  - ~~The Admin can make every kind of entry~~ Replaced on 2026-12-18: the Admin makes no new
    entries (403 on all six entry endpoints); it cancels, resolves and corrects. Tests and
    `seed_demo` still call the services as the Admin for back-dated setup rows
    (`stock/tests/helpers.through_service`). Accept and dispute belong to the receiving manager
    only.
  - Nobody adjusts a mess's stock (user decision 2026-12-18); adjustments are the Store Manager's,
    at the store.
  - Correct: the Store Manager corrects store receipts, wastage and adjustments; a Mess Manager
    their own consumption and wastage; the Admin everything. Only the Admin corrects an accepted
    issue or return (both sides confirmed it) and the rows of a resolved dispute.
  - Correct checks the balance after both rows, so a receipt of 100 can become 90 when 80 are gone.
  - The Admin's correction of an accepted issue or return (user decision, 2026-12-16): with the same
    item and mess, the new row is `ACCEPTED` at once, with an event by the Admin. With another item
    or mess it starts as `PENDING`, because the other side never confirmed that.
  - The trigger allows such an `ACCEPTED` row only in the request that holds the reversal of an
    accepted row of the same type, item and mess, and only once per request.
  - A correction of the reissue of "Resolve as loss" also counts at once. It does not change the
    wastage row of the loss: the Admin corrects that row too, if it is wrong. The new issue has no
    `disputed_issue`.
  - The rows of "Resolve as loss" have the date of the disputed issue.
  - The Store Manager sees the rows that touch the store, not what happens inside a mess.
  - `invoice_no` is optional, because a vendor may give no bill.
- Teachers' review changes (2026-12-18, plan [role-changes-2026-12.md](role-changes-2026-12.md)):
  - Vendor bill: `stock.ReceiptBill`, one per `StockRequest`, bytes in Postgres, append-only by
    trigger (migration 0004). `POST/GET /api/stock/movements/<pk>/bill/`. Type from magic bytes,
    2 MB, body size checked before Django reads it. A correction is a new save, so its rows have
    no bill; the bill stays on the original receipt row.
  - Reports: `reports/scope.py` limits every report to the role's History rows. Pages at
    `/store/reports/:report` and `/mess/reports/:report`; one `pages/reports/ReportsPage.jsx`.
  - Decided (user, 2026-12-18): nobody records a new entry older than 3 days.
  - Open: nobody can use up an inactive mess's stock once its manager is gone. Needs a user
    decision.
  - "One consumption row per mess, item and date" is checked under the item lock. A constraint
    cannot express it, because whether a row is reversed is in another row.

## Known limit
Each refresh replaces the cookie and ends the old refresh token. If two tabs refresh at the same
moment (for example when the browser restores its tabs), one can fail and the user must log in
again. College Helpdesk has the same limit.

The built-in PDF font (Helvetica) lacks non-Latin characters such as Hindi/Devanagari; characters
outside `cp1252` are replaced with `?` in PDF exports (CSV and Excel preserve full UTF-8).

## Left for later stages
- Part 4 checks not yet done: Excel and PDF on a phone, the wake-up after sleep, and five wrong
  passwords from two networks.
- Small UI issue: editing a row while a save runs can show the old value's error on that row.
- Real use needs the list in "Before real use" in [stage-7-hosting.md](stage-7-hosting.md).

## Next step
Send the demo to the teachers and collect feedback. Then finish the open Part 4 checks.
