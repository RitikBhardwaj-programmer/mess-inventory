# Finish v1: how to continue with any coding agent

> **Done on 2026-12-16:** the code of stages 4 to 7 is on `main`. Only the hosting steps are left:
> see "Next step" in [mess-inventory-state.md](mess-inventory-state.md). The text below is kept as a
> record, and its section "Rules for the agent" still applies to new work.

Written 2026-12-16. Use this when Claude is not available. It needs no chat history.

## Where the project stands
- Stages 1 to 3 are on `main`. Stage 4 (stock ledger) is finished on `feature/ledger`
  (commit `09cae35`), tested and reviewed, **not merged**. 561 backend tests pass.
- There is no GitHub repository yet, so CI has never run.
- The screens are placeholders, except login and change password.

## What is left
| Order | Work | Plan | Branch |
| --- | --- | --- | --- |
| 1 | Merge stage 4 | below | `feature/ledger` into `main` |
| 2 | Stage 5: reports, exports, demo data | [stage-5-reports.md](stage-5-reports.md) | `feature/reports` |
| 3 | Stage 6: all screens, in four parts (6a to 6d) | [stage-6-frontend.md](stage-6-frontend.md) | `feature/frontend` |
| 4 | Stage 7: GitHub, CI, hosting | [stage-7-hosting.md](stage-7-hosting.md) | `feature/demo-deploy` |

Do them in this order. Use a new agent chat for stage 5, for each part of stage 6, and for stage 7.

## Step 1: merge stage 4
Run from the repository root. Each command must succeed before the next one.

```powershell
git status --short
```

It must print nothing. Then:

```powershell
git switch main
```

```powershell
git merge --ff-only feature/ledger
```

```powershell
git switch -c feature/reports
```

Merge each later stage in the same way, after its checks pass.

## Step 2: start a stage
1. Start Docker Desktop, then the database: `docker compose up -d --wait`.
2. Open the folder `C:\Users\DELL\nit-srinagar\mess-inventory` itself as the workspace in
   Antigravity (or Codex). Pick the strongest model that you have.
3. Paste this prompt. Change the file name, and for stage 6 also name the part:

```text
Build stage 5 of this project. Follow docs/plans/stage-5-reports.md exactly.
Read first: docs/plans/continue-v1.md (section "Rules for the agent"),
docs/specs/mess-inventory-spec.md, docs/plans/mess-inventory-state.md.
The branch is already created. Write the tests from the acceptance criteria. Run every command in
the section "Checks" and fix the real cause of each failure. If something you need is missing,
say exactly what and stop. Never mock, substitute or guess. At the end, report each acceptance
criterion as met or not met, the real command results, and what is not verified.
```

Use the normal app chat, not the headless `agy -p`. In the chat you can click Allow, so the agent can
run the tests. A headless run stops at the first refused command and still reports success.

## Step 3: check a stage before you merge it
1. Run the commands in "Checks" yourself. Do not trust a report without this.
2. Ask a **different** agent for a review. With Codex, in PowerShell:

```powershell
codex exec -s read-only -c 'windows.sandbox="unelevated"' "Review the diff main..HEAD against docs/specs/mess-inventory-spec.md and the plan of this stage in docs/plans. Report only real defects: wrong numbers, access to another mess's data, inputs that cause a 500, missing tests. Give file, line and a failure scenario for each. Do not read .env. Change nothing."
```

3. Give real findings back to the first agent. Run the checks again.
4. Commit, then merge as in step 1.

## Checks
Backend (the database must run):

```powershell
cd backend; .venv\Scripts\python.exe -m pytest --cov; .venv\Scripts\ruff.exe check .; .venv\Scripts\ruff.exe format --check .; .venv\Scripts\python.exe manage.py makemigrations --check --dry-run; cd ..
```

Frontend (from stage 6 on):

```powershell
cd frontend; npm run lint; npm run test; npm run build; cd ..
```

Two test runs at the same time use the same test database and fail. Run one at a time.

## Rules for the agent
- The spec defines "done". If a plan and the spec disagree, say so and stop.
- **Never change `backend/stock/services.py`, `backend/stock/models.py` or a stock migration** to make a
  report or a screen easier. They are reviewed. If you think that one is wrong, report it.
- Every balance comes from `stock.services.effect_on`, `balance` or `balances`. Never write a second
  formula.
- Never delete, skip or weaken a test to get a pass. After two failed attempts at one problem, stop
  and explain it.
- Never read, print or commit `.env`. No password, key or token in the code, a test output or a
  commit.
- No new dependency. The plans name every allowed one.
- Never use `git reset --hard`, `git clean`, `git push --force` or `git stash`, and never delete a branch or
  a Docker volume. `manage.py flush` erases the database: never run it.
- Commit only the files of the stage. Use a short message that starts with a verb.
- Copy the style of the existing code: `backend/stock/views.py` for an API,
  `frontend/src/pages/auth/ChangePasswordPage.jsx` for a form.
- Update `docs/plans/mess-inventory-state.md` (done, decisions, not verified, next step) and the
  README in the same stage.

## Decisions that only the user makes
| Decision | Needed at | Recommendation |
| --- | --- | --- |
| Can a Mess Manager adjust their own mess's stock after a count? Now: Admin only | Before 6c | Keep Admin only |
| `gunicorn` as a new dependency | Stage 7 | Yes. Django's `runserver` is not safe for the internet |
| A Neon account for the demo database | Stage 7 | Yes, see stage 7 |
| A private GitHub repository | Stage 7, or earlier for CI | Yes, as soon as you are on the phone hotspot |
| Real use with real data | After the demo | Only with approval from the college |

## Known problem in the other project
College Helpdesk has the login fault that was fixed here as M1: letters that look like ASCII (`ſ`, `ı`) give
more guesses than the login limit allows. This was found by reading its code, not by a test. Fix: refuse a
non-ASCII email in its `LoginSerializer`, `RegisterSerializer` and `AdminCreateUserSerializer`. Commit
`6890e80` in this repository shows the fix and its tests.
