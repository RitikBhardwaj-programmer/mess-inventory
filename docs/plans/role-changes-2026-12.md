# Role changes and bill upload (teacher review, 2026-12-18)

## Goal
Four changes from the teachers' review:
1. The Store Manager can attach the vendor bill/challan to a receipt (optional, one file).
2. The Store Manager and the Mess Manager can view and download reports (CSV/XLSX/PDF).
3. The Admin no longer makes stock entries (no "New entry" page, no entry API).
4. Only the Admin creates and edits items and units. The Store Manager gets read-only access.

User decisions (2026-12-18): Admin loses the entry API too; files go in the database; the file is
optional; report data for each manager is the same data as their History page.

## Changes

### A. Catalog: items and units Admin-only (backend + frontend)
- `catalog/views.py`: units and items become `IsAdminRole | ((IsStoreManager | IsMessManager) & ReadOnly)`.
- `UnitsPage.jsx`: `canEdit` is the Admin. `ItemsPage.jsx`: the same check.
- `ReceiptPage.jsx`: remove the "New item" dialog. Show a hint: "Item missing? Ask the Admin."
- Update the role tests in `catalog/tests/test_ac10_roles.py` and `test_units.py` to the new rule.

### B. Admin entries removed
- `stock/views.py`: drop `IsAdminRole` from Receipt, Issue, Return, Consumption, Wastage and
  Adjustment views. Cancel/resolve/correct views keep the Admin.
- `App.jsx` and `Nav.jsx`: remove `/admin/entries/new`; delete `AdminEntriesPage.jsx`.
- Remove the `embedded` prop of the entry pages if nothing else uses it.
- The services still accept an Admin actor, so `seed_demo` (back-dated demo rows) keeps working.
  The 3-day back-dating rule now has no way in through the API, except Admin corrections.
- Update the stock role tests that expect an Admin entry to succeed: they now expect 403.

### C. Reports for both managers
- `reports/views.py`: report views (not the dashboard) allow all three roles. A new
  `reports/scope.py` applies the role rule after the filter is valid:
  - Mess Manager: `mess` is forced to their own mess; another mess id gives 404. Item ledger and
    losses: `location` must be their own mess (default to it). All 5 reports.
  - Store Manager: Issues (all messes), Item ledger and Losses with `location=store` only.
    Consumption and Issued-vs-consumed give 403 (the Store Manager cannot see mess consumption in
    History either).
- Frontend: move `ReportsPage.jsx` to `pages/reports/`, make the report list and the filters
  role-aware, add routes `/store/reports/:report` and `/mess/reports/:report`, and a "Reports" nav
  link for both roles.
- New tests in `reports/tests/test_ac10_report_roles.py` for each role and report.

### D. Bill/challan upload
- Model `stock.ReceiptBill`: one-to-one with `StockRequest` (one receipt save = one request),
  `filename`, `content_type`, `size`, `data` (BinaryField), `uploaded_by`, `uploaded_at`.
  A separate table, because the ledger rows are append-only (trigger).
- Endpoint `/api/stock/movements/<pk>/bill/`:
  - `POST` (multipart, Store Manager only, receipt rows only, only when no bill exists yet): 409 if
    one exists.
  - `GET`: download for Admin and Store Manager when the row is visible to them.
- Validation: max 2 MB; type from the file's first bytes (PDF `%PDF-`, PNG, JPEG), not from the
  name or the client's content type; filename cleaned. Response with `Content-Disposition:
  attachment`, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store`.
- `MovementSerializer`: add `has_bill` for receipt rows.
- `ReceiptPage.jsx`: optional file input; after the receipt saves, upload the file to the first new
  row. If the upload fails, the receipt stays saved and the message says to attach it from History.
- `MovementDetailPage.jsx`: "Download bill" when present; "Attach bill" for the Store Manager when
  absent.
- Migration `stock/0004_receiptbill.py`.

### Docs
- Spec: role table, reports section, receipt section. State file and README if they list roles.

### Decisions made while building (2026-12-18)
- Mess stock adjustment: nobody (user). Adjustment is Store Manager only, at the store.
- A bill is never replaced or deleted (409 on a second upload; DB trigger), like the ledger.
- No `DATA_UPLOAD_MAX_MEMORY_SIZE` change: Django does not count file parts there. The view
  checks `Content-Length` before `request.FILES` instead.
- From the review: the rows of a correction take no bill (the API field `takes_bill` is false,
  POST gives 404). The bill stays on the original receipt, which still accepts one afterwards.
  Without this, a corrected delivery could get a second bill.
- From the review: a Mess Manager's report for any mess id but their own is 404 before validation,
  so 400 against 404 no longer tells which mess ids exist.
- Entries older than 3 days: nobody records them (user, 2026-12-18). The managers' error says
  "Older entries cannot be recorded." instead of "Ask the Admin".
- Open, for the user: the stock of an inactive mess has no role that can use it up once its
  manager is gone (see the spec, section 8).

## Risks
- Uploads: file type spoofing, large bodies. Covered by the magic-byte check, the size limit before
  the read finishes (`DATA_UPLOAD_MAX_MEMORY_SIZE` / `FILE_UPLOAD_MAX_MEMORY_SIZE`), and download
  as attachment only.
- Neon free storage is 0.5 GB: 2 MB per bill is about 250 large bills; typical phone photos of a
  challan are smaller. Estimate, not measured.
- Report scope leaks: every role/report pair gets a test, including another mess's id.
- Existing tests that encode the old roles change; that is the new requirement, not a weaker test.

## Verification
- Backend: `pytest` (full suite, 595 before), `ruff`. Frontend: `vitest`, `eslint`, `vite build`.
- Manual: run locally, log in as each role, receive with a PDF and a PNG, download it, open each
  report and one export per role.

## Routing card
| Phase | Agent | Model | Effort | Why |
|---|---|---|---|---|
| Explore + plan | main session | opus | high | done; permissions and upload are quiet-failure areas |
| Build A–D | main session | opus | high | context is already loaded and small; auth and upload rules fail quietly |
| Review of the diff | subagent | opus | high | independent eyes on permissions and the upload endpoint |
| Browser check of 3 roles | main session (built-in browser) | opus | medium | short click-through |

Codex handoffs: none (each piece touches shared files; the brief would need the whole repo).
Antigravity handoffs: none (same reason; available if you want a UI click-through on Gemini quota).
Switch needed: none.
