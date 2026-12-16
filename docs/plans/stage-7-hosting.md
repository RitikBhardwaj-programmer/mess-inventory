# Stage 7: GitHub, CI and hosting

Read [continue-v1.md](continue-v1.md) first ("Rules for the agent"). Branch: `feature/demo-deploy` from `main`, with stages 5 and 6
merged. The result is one public HTTPS link for the teachers, at no cost, with demo data only.

## Design
```
Browser ──HTTPS──▶ Render proxy ──▶ gunicorn ──▶ Django
                                                  │  /api/*        → DRF
                                                  │  /assets/*     → WhiteNoise (frontend/dist)
                                                  │  other address → index.html
                                                  ▼
                                         Neon PostgreSQL 16 (TLS)
```
The app and the API have one address, so the login cookie (`SameSite=Strict`) works.

### Why not a free Render database
The master plan said "Render free Postgres". That does not work now. Render allows **one** free database per workspace, and it expires
after 30 days ([Render docs](https://render.com/docs/free), read 2026-12-16). The College Helpdesk demo uses that place until about
2027-01-13.

| Option | Result |
| --- | --- |
| **Neon Free (recommended)** | 1 GB per project, 100 compute hours a month; its page names no expiry ([Neon plans](https://neon.com/docs/introduction/plans), read 2026-12-16). Needs a new account |
| Wait for the end of the helpdesk demo | No new account, but the database still ends after 30 days |
| Paid Render database | Costs money each month. Not needed for a demo |

The 750 free web hours of Render are shared by all free services of the workspace. Both demos sleep after 15 minutes without visitors, so
this is enough for normal use. Do not use a "keep awake" service: two apps that never sleep need about 1,460 hours.

## The user must approve or do
- [ ] The new dependency `gunicorn>=27.0,<28.0` (the version range that College Helpdesk uses).
- [ ] A Neon account (sign in with GitHub). Enter no payment card.
- [ ] A **private** GitHub repository, and the push. The college network blocks github.com: use the phone hotspot.
- [ ] In Render: allow access to this one repository, and type the secrets.
- [ ] Send the link and the demo passwords to the teachers privately.

An agent must never ask for a password or a connection string in the chat. The user types secrets only into the Render page.

## Part 1: GitHub and CI
Do this first. CI has never run, and it can find problems that Windows hides. Look for secrets before the first push: `.env` must not be in
the history. This command must print nothing:

```powershell
git log --all --oneline -- .env
```

Then, on the hotspot, with `main` checked out:

```powershell
gh repo create mess-inventory --private --source . --remote origin
```

```powershell
git push -u origin main
```

```powershell
gh run watch
```

Fix CI on a branch until both jobs are green. Do not remove a check.

## Part 2: code changes
| File | Change |
| --- | --- |
| `backend/requirements.txt` | Add `gunicorn` |
| `backend/config/settings/base.py` | `FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"`. Add `sslmode` to the database `OPTIONS` from `POSTGRES_SSLMODE`, only when it is set |
| `backend/config/settings/prod.py` | See below |
| `backend/config/views.py`, `urls.py` | The `spa` view and the catch-all route, copied from College Helpdesk |
| `render.yaml` | New, see below |
| `.env.example` | The new variable names, without values |
| `README.md` | "Demo deploy" section: steps, limits, how to update, how to roll back |

`prod.py`:
- Add `RENDER_EXTERNAL_HOSTNAME` to `ALLOWED_HOSTS` when Render sets it.
- `CSRF_TRUSTED_ORIGINS` from `RENDER_EXTERNAL_URL`.
- `WHITENOISE_ROOT = FRONTEND_DIST`.
- Keep the proxy header, the HTTPS redirect, the secure cookies and the short HSTS time. The host has a temporary `onrender.com` name, so
  no preload and no subdomains. `check --deploy` warns about those two (`security.W005`, `W021`): this is intended.
- `connect_timeout` 10, because Neon sleeps after 5 minutes and needs a moment to wake.

Catch-all route, last in `urls.py`: `re_path(r"^(?!api(?:/|$)).*$", spa, name="spa")`. An unknown `/api/...` address must still give a JSON 404. The
helpdesk code is in `C:\Users\DELL\college-helpdesk\backend\config\` (`views.py`, `urls.py`, `settings/prod.py`, `tests/test_prod.py`).

`render.yaml`: start from `C:\Users\DELL\college-helpdesk\render.yaml`, with these differences:
- No `databases:` block. The service name is `mess-inventory`, the plan `free`, the region `singapore`.
- The same build command: install Python packages, `npm ci --include=dev`, `npm run build`, `collectstatic`.
- Start command:

```yaml
startCommand: >-
  cd backend &&
  python manage.py migrate --noinput &&
  python manage.py seed_demo &&
  exec gunicorn config.wsgi:application --bind 0.0.0.0:$PORT
  --workers 2 --threads 4
  --access-logfile - --access-logformat '%(m)s %(U)s %(s)s xff="%({x-forwarded-for}i)s"'
```

  The free plan has no shell, so setup runs at each start. Each command does only what is missing. `createcachetable` is not needed: the
  migration `accounts/0005` makes the table. The log format leaves out the query string.
- Environment variables:

| Name | Value |
| --- | --- |
| `PYTHON_VERSION`, `NODE_VERSION` | As in the helpdesk file |
| `DJANGO_SETTINGS_MODULE` | `config.settings.prod` |
| `DJANGO_SECRET_KEY` | `generateValue: true` |
| `ALLOWED_EMAIL_DOMAIN` | `nitsri.ac.in` |
| `NUM_PROXIES` | `"3"` at first; see part 4 |
| `DEMO_DATA` | `"true"` |
| `POSTGRES_SSLMODE` | `require` |
| `POSTGRES_PORT` | `"5432"` |
| `POSTGRES_HOST`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | `sync: false` (typed in Render) |
| `DEMO_ADMIN_PASSWORD`, `DEMO_STORE_PASSWORD`, `DEMO_MESS_PASSWORD` | `sync: false` |

Tests (adapt `test_prod.py` of the helpdesk): a deep link gives `index.html` with `Cache-Control: no-cache`; an unknown `/api/` address gives a JSON
404; a missing build gives 404; `sslmode` is set only with the variable; `check --deploy` has only the two intended warnings; the app does
not start without allowed hosts. Run the whole suite once with `frontend/dist` built.

`gunicorn` does not run on Windows. Test the start command in a Linux container before the push, or accept that the first real run is on
Render, and say so in the report.

## Part 3: first deploy
1. **Neon:** new project `mess-inventory-demo`, PostgreSQL **16**, region Singapore. Open "Connect", switch connection pooling **off**, and use
   that direct host. Migrations and row locks are safest without the pooler.
2. **Passwords:** make three different demo passwords of at least 14 characters in 1Password.
3. Merge `feature/demo-deploy` into `main`, push, and wait for green CI.
4. **Render:** New → Blueprint → the repository `mess-inventory`. Type the secrets.
5. The first start also makes the demo data and can take some minutes. If it fails, read the log. Do not change the database by hand.

## Part 4: check the live site
- [ ] `/api/health/` answers `{"status": "ok", "database": "ok"}`.
- [ ] All three roles can log in. A reload of `/admin/reports/issues` stays on the page.
- [ ] The browser check of stage 6 works on the live site, also on a real phone.
- [ ] `http://` goes to `https://`. The refresh cookie is `HttpOnly`, `Secure` and `SameSite=Strict`.
- [ ] Excel and PDF files open on the phone and on the PC.
- [ ] After 20 minutes without use, the first page opens again (about 1 minute).
- [ ] **`NUM_PROXIES`:** find your public address (search "what is my IP"). Open the site and look at `xff="..."` in the Render log. Count from the
      right until you reach your address: that count is the number. The helpdesk demo had 3 entries, so 3 is likely, but not proven. Too small:
      all visitors share one login limit. Too large: a visitor can fake an address and avoid the limit. Check it again from the phone network.
- [ ] Five wrong passwords block that email on one network, while another network can still log in.

## Roll back
In Render, open "Events" and choose "Rollback" on the last good deploy. A migration is not undone by this. So before a deploy with a new
migration, make a Neon branch (a free copy of the database).

## Limits to tell the teachers
- It is a demo with invented data, not an official service of the college.
- The first page needs about 1 minute after a quiet time.
- The demo data has fixed dates from the first start. After one day, "no consumption yesterday" lists all messes. That is correct.

## Before real use (not part of v1)
The free demo must not hold real data. Real use needs all of these:
1. Written approval from the hostel office or the college, and a decision on the server and the college name.
2. A server that does not sleep, and a database with **daily backups**. Test one restore before the first real entry.
3. `DEMO_DATA` removed, a new empty database, a new secret key, real accounts made by the Admin, and the demo footer line changed.
4. Error monitoring (Sentry is in your Student Pack) that sends no personal data.
5. Opening stock: the Admin counts the store and each mess, and enters it as an adjustment with the reason "opening stock".
6. Two weeks with one mess, together with the paper register. Compare both each week, then add the other messes.
7. A half-page guide for each role, and one person who resets passwords.

## Done when
- CI is green on GitHub, every box in part 4 is checked, and the README has the link, the steps and the limits.
- `NUM_PROXIES` is proven with a known address.
- The state file says what is live, and has no password in it.
