# Mess Inventory: Spec v1 (draft)

Status: open questions answered 2026-12-14 (section 11); awaiting the user's approval together with the build plan. Solo project. It is for real use at NIT Srinagar after the teachers confirm it.

## 1. Problem
The hostels have one central store. A store manager receives food items from vendors and issues them to 9–10 hostel messes. Today these records are on paper. So nobody can quickly answer: "How much rice did Mess X get last month?", "How much does the store hold now?" or "What did Mess Y actually use?"

## 2. Goals (v1)
- Record every stock movement: vendor → store → mess → consumed.
- Show the current stock of the store and of each mess at any time.
- Give the admin reports by mess, item and date range.
- Make each store → mess handover need a confirmation from both sides.

## 3. Not in v1 (later)
- Prices, costs, cost per diet, vendor bills, purchase orders.
- Batch, expiry and FIFO tracking.
- Pack-size conversion (e.g. 1 bag = 50 kg). In v1, the manager enters the base unit (50 kg).
- Menu-based expected consumption, student features, mobile app, email notifications.
- Indents (a Mess Manager's written request for items from the store).
- Deputy managers (more than one Store Manager, or a second user per mess).

## 4. Roles
| Role | Who | Can do |
|---|---|---|
| Admin | Warden / hostel office | Manage items, categories, messes, vendors, users. See all stock and all reports. Resolve disputes. |
| Store Manager | Central store manager | Add and edit units. Add and edit items (name, category, unit, reorder level, active or not) from the existing categories, also straight from the receipt form when a vendor brings something new. Record vendor receipts. Issue stock to messes. Record store wastage and stock adjustments. See store stock and all issues. |
| Mess Manager | One per hostel mess | See issues sent to their own mess. Accept or dispute them. Record daily consumption and mess wastage. See only their own mess's stock and history. |

There is exactly one active Store Manager. Each mess has exactly one active Mess Manager, and a Mess Manager is linked to exactly one mess. The Admin can replace either (deactivate the old account, link a new one); history keeps the old name. They never see other messes (the API returns 404 for them, as in College Helpdesk).

## 5. Data model
- **Unit**: code (`kg`, `g`, `L`, `mL`, `pcs`, `dozen`, `packet`), name, `allows_decimal` (e.g. `pcs` = no). The Store Manager owns units; the Admin can only view them. The common units above are pre-loaded.
  - **Duplicate check:** before saving, the system normalises the code and the name: lower case, spaces and dots removed, a plural "s"/"es" removed, and known aliases mapped (`kgs`, `kilo`, `kilogram` → `kg`; `ltr`, `litre`, `liter` → `l`; `pc`, `piece`, `nos` → `pcs`; `doz` → `dozen`). If the result matches an existing unit, the save is rejected with "Same as existing unit: kg".
  - **Editing:** the name can change at any time. The code can change, and the new code also goes through the duplicate check. `allows_decimal` cannot change from yes to no if any movement already uses a decimal quantity in that unit. A unit in use cannot be deleted.
- **Category**: name (Grains, Pulses, Dairy, Vegetables, Fruits, Spices, Oil, Other).
- **Item**: name (unique, case-insensitive), category, unit, reorder_level (optional), is_active. An item's unit cannot change after its first movement.
- **Mess**: name (unique, ignoring case), hostel name, is_active. A mess with an active Mess Manager cannot be switched off, and a Mess Manager cannot be activated while their mess is off.
- **Vendor**: name (unique, ignoring case), phone (optional), is_active.
- **User**: email, name, role, mess (only for a Mess Manager).
- **StockMovement** (the ledger: append-only, rows are never edited or deleted):
  - `type`: `RECEIPT`, `ISSUE`, `RETURN`, `CONSUME`, `WASTE`, `ADJUST`, `REVERSAL`
  - item, quantity (decimal, > 0, up to 3 decimal places)
  - `location`: `STORE` or a mess (where the stock changes)
  - date (the business date), created_by, created_at, note
  - vendor and invoice_no (for `RECEIPT` only)
  - status (for `ISSUE` and `RETURN` only): `PENDING`, `ACCEPTED`, `DISPUTED`, `CANCELLED`
  - reverses (link to the row a `REVERSAL` cancels), reason (required for `ADJUST`, `WASTE` and `REVERSAL`)

### Stock rules
- **Store stock** = RECEIPT − ISSUE (not cancelled) + RETURN (accepted) − store WASTE ± store ADJUST.
- **Mess stock** = ISSUE (accepted) − RETURN (not cancelled) − CONSUME − mess WASTE ± mess ADJUST.
- An issue leaves the store when it is created. It enters the mess only when the Mess Manager accepts it (or by the Admin: a resolved dispute, or the correction below).
- A correction is a `REVERSAL` row plus a new row. The UI shows this as one "Correct" action.
- Only the Admin corrects an accepted issue or return. If the item and the mess stay the same, the new row is accepted at once, so a wrong quantity or date can be corrected after the stock is partly used. The history shows that the Admin's correction accepted it, when and why. If the item or the mess changes, the new row starts as pending and the receiver must accept it. No correction can make a balance negative.

## 6. Main flows
1. **Receipt:** Store Manager picks vendor, date and invoice number, then adds item rows with quantities. One save creates one `RECEIPT` row per item.
2. **Issue:** Store Manager picks a mess and a date, then adds item rows. The system blocks a quantity above the store stock. Rows start as `PENDING`.
3. **Acknowledge:** The Mess Manager sees pending issues. They accept each one, or dispute it with a required note (e.g. "received 80 kg, not 100 kg"). A disputed issue is out of the store but not yet in the mess. It shows on the admin dashboard. Only the Admin resolves it, after checking with both managers, and the Admin's resolution note is required. The three outcomes:
   - **Cancel (the store was wrong):** the Admin cancels the issue, so its full quantity returns to the store. The Store Manager then issues the true quantity as a new issue, which the mess accepts as usual.
   - **Confirm (the mess was wrong):** the Admin confirms the issue as it stands. It becomes `ACCEPTED` and the full quantity enters the mess.
   - **Lost in transit (the goods are really missing):** the Admin cancels the issue. The Store Manager reissues the quantity that arrived. The Admin records a store `WASTE` row for the missing quantity with reason "lost in transit" and a link to the disputed issue. The UI offers this as one "Resolve as loss" action that saves the cancel, the reissue (already accepted, because the mess stated the received quantity) and the waste row in one transaction.
   - The Store Manager cannot cancel or confirm a disputed issue. A Mess Manager cannot change a dispute after the Admin resolves it.
4. **Daily consumption:** The Mess Manager opens a date. The page lists every item that the mess has in stock. They enter the quantity used per item and save. There is at most one consumption row per mess, item and date (a correction uses Correct). The system blocks consumption above the mess stock.
5. **Return:** The Mess Manager sends unused stock back. The Store Manager accepts it.
6. **Wastage / adjustment:** A row with a required reason, e.g. "rats", "spoiled" or "physical count difference".

## 7. Reports and screens
- **Admin dashboard:** store stock per item, low-stock items (stock ≤ reorder level), pending and disputed issues, messes with no consumption entry yesterday.
- **Issue report:** item × mess quantities for a date range, with filters for mess, item and category.
- **Consumption report:** the same table for consumption, plus issued vs consumed per mess.
- **Item ledger:** every movement of one item at one location, with the running balance.
- **Losses report:** all `WASTE` rows by reason, including "lost in transit", for a date range, so the admin can spot repeat losses.
- **Export:** CSV, Excel (.xlsx) and PDF for every report. Each export uses the report's current filters and shows the title, date range, filters, generation time and the user who exported it. The PDF is A4 and repeats the table header on each page, ready to print and sign.
- **Mess Manager home:** pending issues, today's consumption form, the mess's current stock.

## 8. Rules and edge cases
- Quantities: > 0. Whole numbers for units with `allows_decimal = false`.
- Dates: never in the future. A Store Manager or Mess Manager can back-date an entry by at most 3 days (today and the 3 days before). Only the Admin can enter an older date, and the note is then required.
- An inactive item, mess or vendor stays in history and reports but is missing from new-entry forms. Exception: remaining stock can still be used up. An inactive item cannot be received or issued, but its remaining stock can be consumed, wasted, returned or adjusted. The Admin can do the same for the remaining stock of an inactive mess.
- Two writes take the last 10 kg at the same time (e.g. a double-clicked Save, or the Admin's loss resolution while the Store Manager issues): the second request fails (row lock on the stock check).
- Every write records who did it and when. Ledger rows have no edit or delete endpoint, even for an admin.

## 9. Stack
Same as College Helpdesk, so code and knowledge carry over: Django + DRF, SimpleJWT (email + password, `nitsri.ac.in` addresses), PostgreSQL (Docker in dev), React + Vite, the NIT Srinagar look. Exports are made on the server: `openpyxl` for Excel and `reportlab` for PDF (two new dependencies beyond the helpdesk stack). A separate repo and a separate app, not a module inside the helpdesk.

Hosting for now: a free demo host for the teachers (Render free tier, as the helpdesk demo), with demo data only. Real use later needs college approval and a decision on a college server.

## 10. Acceptance criteria
- AC1: An admin can create a category and item. A Store Manager can create and edit units, and create and edit items (also create them from the receipt form), but not categories. An Admin or Mess Manager cannot create or edit a unit (403). A unit that matches an existing one after normalisation (e.g. "Kgs", "kilogram", "K.G." when `kg` exists) is rejected. A duplicate item name (any case) is rejected for both. The audit log records who created and who edited each item.
- AC2: A Store Manager can record a receipt with several items, and the store stock rises by those amounts.
- AC3: An issue above the store stock is rejected. A valid issue lowers the store stock at once and shows as pending to that mess only.
- AC4: Mess stock rises only after the Mess Manager accepts. For a disputed issue: Admin cancel returns the full quantity to the store; Admin confirm adds the full quantity to the mess; "Resolve as loss" leaves store −issued, mess +received, and a store `WASTE` row for the difference, saved together or not at all. Only an Admin can resolve a dispute (Store Manager and Mess Manager get 403).
- AC5: A Mess Manager can record daily consumption. Consumption above the mess stock is rejected.
- AC6: A Mess Manager cannot read or change any other mess's data (API returns 404).
- AC7: The admin issue report for a date range matches the sum of the accepted and pending issues in the ledger, for every mess and item.
- AC8: A correction never edits a ledger row; it adds a reversal row, and the balances stay correct.
- AC9: Every report exports to CSV, Excel and PDF with the same numbers as on screen. Quantities stay numbers in Excel (not text), and a PDF of more than one page repeats the table header.
- AC10: Each role reaches only its own screens and endpoints.

- AC11: A Store Manager or Mess Manager entry dated more than 3 days ago, or in the future, is rejected. An Admin can enter an older date only with a note.

## 11. Decisions on the open questions (user, 2026-12-14)
1. Back-dating: 3 days for non-admins (AC11).
2. One Store Manager only; deputies are v2.
3. One Mess Manager per mess only; deputies are v2.
4. Indents are v2.
5. Hosting: a free host for the teacher demo first.
