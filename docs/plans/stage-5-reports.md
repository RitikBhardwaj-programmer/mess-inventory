# Stage 5: reports, exports and demo data

Read [continue-v1.md](continue-v1.md) first ("Rules for the agent"). Spec: sections 5, 7, 8 and AC6, AC7, AC9,
AC10. Branch: `feature/reports` from `main` (with stage 4 merged).

## Goal
An Admin API for the dashboard and five reports. Every report downloads as CSV, Excel and PDF with the
same numbers as the JSON. One command fills an empty database with demo data.

## Files
| File | Content |
| --- | --- |
| `backend/reports/tables.py` | `Report`, `Section` and `Column` dataclasses, `format_quantity()` |
| `backend/reports/queries.py` | One function per report. Returns a `Report` |
| `backend/reports/dashboard.py` | The dashboard data |
| `backend/reports/exporters.py` | `to_csv(report)`, `to_xlsx(report)`, `to_pdf(report)`; each returns bytes |
| `backend/reports/filters.py` | Serializers that check the query parameters |
| `backend/reports/views.py`, `urls.py` | Thin views |
| `backend/config/urls.py` | Add `path("api/", include("reports.urls"))` |
| `backend/stock/management/commands/seed_demo.py` | Demo data (with the two `__init__.py` files) |
| `backend/reports/tests/`, `backend/stock/tests/test_seed_demo.py` | Tests |

The `reports` app exists and is in `INSTALLED_APPS`. It has no models and needs no migration. `openpyxl` and
`reportlab` are in `requirements.txt`.

## Endpoints
All are `GET`, under `/api/reports/`, with `permission_classes = [IsAdminRole]`. Other roles get 403. They use the
movement list and the balance API for their own data.

| Path | Filters |
| --- | --- |
| `dashboard/` | none |
| `issues/` | `date_from`, `date_to`, `mess`, `item`, `category` |
| `consumption/` | the same |
| `issued-vs-consumed/` | the same |
| `item-ledger/` | `date_from`, `date_to`, `item` (required), `location` (required: `store` or a mess id) |
| `losses/` | `date_from`, `date_to`, `location`, `item`, `category` |

Rules for the filters:
- `date_from` and `date_to` are required. `date_from` after `date_to`, or more than 366 days, is 400.
- `mess`, `item` and `category` take one id. An unknown id is 400 on that field. Use `IdField`.
- An inactive item or mess is allowed, because it stays in the reports.
- `export=csv|xlsx|pdf` gives a file. Any other value is 400. **Do not name this parameter `format`:** DRF
  reserves it and answers 404.

## Exact meaning of the numbers
A row is **in force** when it is not a `REVERSAL` and `reversal__isnull=True`. Every report below, except the item
ledger, counts only rows in force. All dates are the business date (`date`), not `created_at`.

| Report | Rows | Layout |
| --- | --- | --- |
| Issues | `ISSUE` with status `PENDING` or `ACCEPTED` (AC7) | One line per item, one column per mess, one total column |
| Consumption | `CONSUME` | The same |
| Issued vs consumed | see below | One line per mess and item |
| Losses | `WASTE`, at the store and the messes | Two sections: totals by reason and item, then every row |
| Item ledger | every row with an effect at the location | Opening balance, rows, closing balance |

- **Never add quantities of different items.** kg and L cannot be added, so there is no grand total line. Show the
  unit in its own column.
- Issues and consumption: the columns are the messes with at least one value, in name order. If the filter names a
  mess, show only that column. Lines without any value are left out.
- Issues: add the note "Disputed issues are not included: N", with the count of disputed issues in force for the
  same filters.
- Issued vs consumed: `issued` (accepted `ISSUE`), `returned` (`RETURN` not cancelled), `consumed`, `wasted`,
  and `difference` = issued − returned − consumed − wasted. Add the note "The difference is not the stock: stock
  from before the first date and adjustments are not in this table."
- Losses, totals: group by reason without case and outer spaces, and by item. Losses, rows: date, location, item,
  quantity, unit, reason, number of the disputed issue (if any), recorded by.
- Item ledger:
  - Use `stock.services.effect_on(location)`. Keep the rows with an effect that is not 0, ordered by `date`, then `id`.
    Reversals are included, so the sum is always right.
  - Opening balance = sum of the effects before `date_from`. The running balance adds each row in Python, as `Decimal`.
  - Columns: date, entry number, type, other side (vendor or mess), in, out, balance, recorded by.
  - A back-dated entry can make the running balance negative for some days, although the current stock cannot be
    negative. Do not hide it. Set `has_negative_day: true` in the JSON and add the note "The balance is below zero
    on some days, because an entry was made with an earlier date."
  - If `date_to` is today and no row has a later date, the closing balance equals `balance(item, location)`. Test this.

## Dashboard
```json
{
  "store_stock": [{"item": 1, "item_name": "Rice", "unit_code": "kg", "balance": "120.000",
                   "reorder_level": "50.000", "is_low": false}],
  "low_stock_count": 0,
  "pending_issues": {"count": 2, "oldest": []},
  "disputed": {"count": 1, "oldest": []},
  "pending_returns": {"count": 0, "oldest": []},
  "messes_without_consumption_yesterday": [{"id": 3, "name": "Jhelum Mess"}]
}
```
- `is_low`: the item is active, has a reorder level, and store stock ≤ reorder level (a stock of 0 counts).
- `store_stock`: every active item, and an inactive one while it has stock.
- `oldest`: at most 10 rows from `MovementSerializer`, oldest first. `disputed` has issues and returns.
- The last list has the active messes without a `CONSUME` row in force for yesterday. "Yesterday" comes from
  `stock.services.today()` (Asia/Kolkata), never from `date.today()`.

## One table, four outputs (AC9)
Each query function returns one `Report`: title, date range, the filters as readable text ("Mess: Jhelum Mess"), notes,
and sections with columns and rows. The JSON, CSV, Excel and PDF all come from this object. No exporter runs a query or
does arithmetic.

JSON shape: `{"title", "date_from", "date_to", "filters": [{"label", "value"}], "notes": [],
"sections": [{"title", "columns": [{"key", "label", "kind"}], "rows": [{...}]}]}`. `kind` is `text`, `date` or
`quantity`. Quantities are strings with 3 decimals, as in the rest of the API.

Header block in every file: title, date range, filters, "Generated on <date and time, Asia/Kolkata>", "Exported by <name>".
Use the full name, else the role. Never the email.

**CSV**
- UTF-8 with BOM, so that Excel shows every character. Use Python's `csv` module.
- Quantities without a thousands separator and without useless zeros: `12.5`, not `12.500`. This is `format_quantity()`,
  also for the PDF. `Decimal.normalize()` alone gives `1E+2`; format it with `"f"`.
- **Formula injection:** a text cell that starts with `=`, `+`, `-`, `@`, tab or carriage return gets a `'` in front. A user
  can name an item `=HYPERLINK(...)`. Do not do this to quantities.

**Excel**
- Quantity cells hold a number (`Decimal`), never text. Date cells hold a date.
- `openpyxl` turns text that starts with `=` into a formula. Set `cell.data_type = "s"` for every text cell.
- `openpyxl` raises `IllegalCharacterError` for control characters. Remove them first.
- Bold header row, frozen below the header, sensible column widths. One sheet per section.

**PDF**
- `reportlab`, A4. Landscape when a section has more than 7 columns, else portrait.
- `LongTable(..., repeatRows=1)` repeats the header on each page. "Page X" and the title are in the footer.
- At the end: lines for "Prepared by" and "Checked by", with name, signature and date.
- Put every text in a `Paragraph`, so that long names wrap. Escape it with `xml.sax.saxutils.escape`: an item named
  `<b` otherwise breaks the file.
- The built-in font has no Hindi letters. Replace a character that the font lacks with `?` and write this limit in the
  README. No new font in v1.

**Response:** correct content type, `Content-Disposition: attachment; filename="issue-report_2026-12-01_2026-12-31.xlsx"`,
`Cache-Control: no-store`. Only fixed text and dates are in the file name.

## Demo data: `manage.py seed_demo`
For the teacher demo and for the browser check of stage 6.
- It runs only when the environment variable `DEMO_DATA` is `true`. Otherwise it stops with a clear `CommandError`. So it
  can never fill a real database by mistake.
- If any `StockMovement` exists, it prints "Demo data exists" and changes nothing. All work is in one transaction.
- Passwords come from `DEMO_ADMIN_PASSWORD`, `DEMO_STORE_PASSWORD` and `DEMO_MESS_PASSWORD`. If one is missing or fails
  Django's password validators, stop. Never print a password. Add the four names, without values, to `.env.example`.
- Accounts: `demo.admin@`, `demo.store@`, and `demo.mess1@` to `demo.mess10@` + `ALLOWED_EMAIL_DOMAIN`, with
  `must_change_password=False`. An existing user is never changed: if one of these emails exists, or another active Store
  Manager does, stop with a clear message.
- 10 messes with invented names ("Demo Mess 1 (Jhelum)"), 4 vendors, about 25 real items over the 8 categories, with
  reorder levels. Use the existing default units and categories.
- Stock for the last 7 days, **only through `stock/services.py`**, with the right person as actor. The Admin makes the
  entries that are more than 3 days old, with a note. Mess Managers accept the issues.
- It must show every feature: 2 pending issues, 1 disputed issue, 1 pending return, 1 resolved loss, store and mess
  wastage, 1 correction, at least 2 low-stock items, and 1 mess without consumption yesterday.
- Use `random.Random(1)`, so that each run gives the same data. (Ruff rule `S311`: add a `noqa` with a reason.)

## Tests
Use the fixtures in `backend/conftest.py`. Move the client and stock fixtures that reports need from `stock/tests/conftest.py`
to `backend/conftest.py`; do not copy them. Make stock entries through the API helpers in `stock/tests/helpers.py`.

- `test_ac7_...`: the issue report equals a sum that the test computes in Python from the ledger, for each mess and item.
  Include pending, accepted, disputed, cancelled, reversed and corrected issues, and rows on both edge dates.
- `test_ac9_...`: for each report, parse the CSV, the `.xlsx` (`openpyxl.load_workbook`) and compare every quantity with the
  JSON. Excel quantities are numbers. For the PDF, test the rows that go into the table, the `%PDF` start, and
  `repeatRows == 1`. Then open a PDF of 3 pages by hand.
- `test_ac10_...`: each endpoint and each export gives 403 to the Store Manager and the Mess Manager, and 401 without a login.
- Item ledger: opening and closing balance, a pending issue at both locations, a reversal, a resolved loss, a negative day.
- Losses: "Rats" and "rats " are one reason; a resolved loss shows its issue number.
- Dashboard: each list, stock exactly at the reorder level, a reversed consumption entry counts as missing.
- Inputs: missing dates, wrong order, 367 days, `item=abc`, an id of 30 digits, `export=exe`, an item named `=1+1`, `<b`
  and one with Hindi letters in all three formats. None may give a 500.
- The number of queries does not grow with the number of rows (`django_assert_max_num_queries`).
- `seed_demo`: it refuses without `DEMO_DATA`, a second run changes nothing, no balance is negative, each feature above exists.

## Done when
- AC7, AC9 and AC10 (for reports) are met, and all checks in `continue-v1.md` pass.
- You opened one Excel file and one PDF of several pages and looked at them.
- The state file has a table of these endpoints and the JSON shape, because stage 6 needs it. The README says how to run
  `seed_demo`.
- An independent review of the diff has no open finding.

## Traps
- A reversal has the same date as the row it reverses. So "leave out both" and "add both" give the same total. Use the first
  one everywhere, except in the item ledger.
- `Sum()` of no rows is `None`, not 0.
- `select_related("mess", "vendor")` joins nullable columns. That is fine for reading; never lock such a query.
- `effect_on()` has joins to the reversed row. Do not combine it with a filter over a to-many relation such as `events`: the
  rows would count twice.
