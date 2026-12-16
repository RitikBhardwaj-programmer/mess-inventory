# Stage 6: all screens

Read [continue-v1.md](continue-v1.md) first ("Rules for the agent"). Spec: sections 4, 6, 7, 8 and AC1, AC5, AC6, AC10, AC11.
The API of stage 4 is in [mess-inventory-state.md](mess-inventory-state.md), that of stage 5 in
[stage-5-reports.md](stage-5-reports.md). Branch: `feature/frontend` from `main`.

The stage has four parts. Use a new agent chat for each, commit after each, and merge after 6d.

| Part | Content |
| --- | --- |
| 6a | Shared pieces, navigation, Admin master data and users |
| 6b | Store Manager |
| 6c | Mess Manager |
| 6d | Admin dashboard, disputes, entries and reports |

The backend does not change. If a screen needs something that the API does not give, stop and report it.

## Design rules
- Keep the look in `frontend/src/index.css`: use its CSS variables and classes (`panel`, `table-scroll`, `meta`). No UI library
  and no new dependency. The college green (`--green`) is decoration only, never text.
- The text must be simple: many users are not computer people. Buttons say what they do: "Save receipt", "Accept", "Correct".
- It must work at 375 px width. Mess Managers will use a phone. Inputs are at least 40 px high, quantity inputs have
  `inputMode="decimal"`.
- Every input has a `<label>`. Errors are text next to the field. Status is never shown by colour alone. Everything works with
  the keyboard.
- Every list has three states: loading, empty ("No pending issues") and error with a "Try again" button.
- Keep the footer line "Demo for review, not an official NIT Srinagar service".

## Part 6a: shared pieces and master data

### Shared pieces (`frontend/src/`)
| File | Content |
| --- | --- |
| `api/useApiGet.js` | Copy from `C:\Users\DELL\college-helpdesk\frontend\src\api\useApiGet.js`. It works with react-hooks lint v7 |
| `api/useAction.js` | Copy from the same folder and adapt |
| `auth/authClient.js` | Add `download(path)`: the same token and one refresh retry as `request()`, but it returns the `Blob` and the file name |
| `lib/dates.js` | `today()` in Asia/Kolkata, `earliestDate(role)`: 3 days back, no limit for the Admin |
| `lib/quantity.js` | Check and show quantities. Keep them as strings |
| `lib/errors.js` | Turn API errors into page messages, field errors and row errors |
| `components/Nav.jsx` | Links of the role, under the brand bar. The current page has `aria-current="page"` |
| `components/DataTable.jsx`, `Pager.jsx`, `StatusBadge.jsx`, `ConfirmDialog.jsx` | `ConfirmDialog` uses the HTML `<dialog>` element |
| `components/EntryRows.jsx` | Rows of item, quantity and unit, with "Add row" and "Remove". Used by every stock form |

Rules for these pieces:
- **Dates:** `new Date().toISOString()` gives the UTC date, which is yesterday before 05:30 in India. Use
  `new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' })`.
- **Quantities:** never compute stock with JavaScript floats (`0.1 + 0.2`). Send the typed text. Accept at most 3 decimals, and
  whole numbers only when `allows_decimal` is false. The server does the final check.
- **`request_id`:** make it once when a form opens (`crypto.randomUUID()`), not at each click. Keep it when the save fails, and
  make a new one only after a success. So a double click or a lost answer cannot save twice. `crypto.randomUUID` works only
  on `localhost` and HTTPS.
- **Errors** have three shapes: `{"detail": "..."}`, `{"field": ["..."]}` and
  `{"rows": {"0": {"quantity": ["Only 5 kg in stock."]}}}`. The serializer can also send `rows` as a list with `{}` for the good
  rows. The existing `errorMessages()` shows `[object Object]` for the last two. Show a row error at its row.
- "This ID was already used for another entry" means that an earlier save worked, and its answer was lost. Show: "Your first save
  may have worked. Check the history before you save again."
- Disable the save button while a request runs.
- Lists of movements and users have pages of 50: `{count, next, previous, results}` with `?page=2`. All other lists are plain
  arrays.

### Routes
Replace the role homes in `App.jsx`. Each route uses `RequireAuth` with its role. Keep the test that an address of another role
goes to the user's own home.

| Admin | Store Manager | Mess Manager |
| --- | --- | --- |
| `/admin` dashboard | `/store` home | `/mess` home |
| `/admin/items`, `/categories`, `/units`, `/messes`, `/vendors`, `/users` | `/store/receipts/new`, `/issues/new` | `/mess/consumption` |
| `/admin/disputes`, `/admin/entries/new` | `/store/returns`, `/wastage/new`, `/adjustments/new` | `/mess/returns/new`, `/wastage/new` |
| `/admin/history`, `/admin/history/:id` | `/store/stock`, `/store/history`, `/store/history/:id` | `/mess/stock`, `/mess/history`, `/mess/history/:id` |
| `/admin/reports/:report` | `/store/items`, `/store/units` | |

### Admin master data
| Page | API | Notes |
| --- | --- | --- |
| Items | `items/` | Name, category, unit, reorder level, active. Filter by category and active. Also for the Store Manager |
| Categories | `categories/` | Admin only |
| Units | `units/` | Admin: read only. Store Manager: add, edit, delete an unused one |
| Messes, vendors | `messes/`, `vendors/` | Switch off with `is_active`; there is no delete |
| Users | `users/` | Create, edit, activate, deactivate, reset password |

- Edit with `PATCH`, and send only the changed fields. Show the server's message for a duplicate ("Same as existing unit: kg").
- The answer to create user and reset password has `temporary_password`, **once**. Show it in a dialog with a "Copy" button and the
  text "You cannot see this again". Never store it, log it or put it in an address.
- A change of role must also send `mess`: `null` for a role without a mess.
- To replace a manager: deactivate the old account, then create the new one. Say this on the page.

## Part 6b: Store Manager
- **Home:** buttons for "Record receipt" and "Issue to a mess", returns that wait for acceptance, and low stock (compare
  `stock/balances/store/` with `reorder_level` from `items/`).
- **Receipt:** vendor, date, invoice number (optional), rows. "New item" opens a dialog in the same form: save it through `items/` and
  select it in the row. The rows that are already typed must stay (AC1).
- **Issue:** mess, date, rows. Each row shows the store stock of its item. Offer only active messes and items.
- **Returns:** accept, or dispute with a required note.
- **Wastage and adjustment:** rows with a required reason; an adjustment also has "Increase" or "Decrease". Do not send `mess`.
- **History:** `movements/` with filters. A row opens its details: who, when, notes and status events. Actions: cancel a pending
  issue; correct a receipt, wastage or adjustment.

### The "Correct" dialog (shared by all roles)
- Show the old values, the fields to change, a required reason, and a choice between "Change it" and "Remove this entry". Removing
  sends `replacement: null`. For a change, send only the changed fields.
- Allowed fields: item, quantity and date for all; also vendor and invoice for a receipt, mess for an issue, reason for wastage,
  direction and reason for an adjustment.
- Say what happens: "The old entry stays in the history. A new entry replaces it."
- Do not offer it on a `REVERSAL`, or on a row with `reversed_by`. Only the Admin sees it on an accepted issue or return.
- After the Admin corrects an accepted issue or return, use the status of the new row: `ACCEPTED` (counts at once) or
  `PENDING` (the item or the mess changed, so the receiver must accept it).

## Part 6c: Mess Manager
The daily page must take under 2 minutes on a phone. This decides whether people use the app.
- **Home:** pending issues with "Accept" and "Dispute", a clear line "Today's consumption is not entered yet", and the stock.
- **Accept:** one click per issue, and "Accept all". "Accept all" sends one request after the other and shows the result of each.
- **Dispute:** a required note, with the hint "For example: received 80 kg, not 100 kg". Say that the Admin will decide.
- **Daily consumption:** choose a date (today and 3 days back). Load `stock/balances/messes/<own id>/?in_stock=true` and the entries
  of that date (`movements/?type=CONSUME&date_from=D&date_to=D`). One line per item: name, stock, quantity input.
  - An item that already has an entry without `reversed_by` shows the quantity and "Correct", not an input.
  - An empty input means "not used" and is not sent. 0 is not allowed, so treat it as empty.
  - Save all lines in one request. Nothing is saved if one line is wrong, so show the error at its line and keep all inputs.
- **Return and wastage:** as in 6b, from the mess's stock. A pending return can be cancelled.
- **History:** own rows. "Correct" only for consumption and wastage.
- No page may ask for another mess. `user.mess` is the own id, `user.mess_name` its name.

## Part 6d: Admin dashboard, disputes, entries and reports
- **Dashboard:** `reports/dashboard/`. Low stock first, then disputes, pending handovers, messes without consumption yesterday, and
  the store stock. Each part links to its page.
- **Disputes:** issues and returns with status `DISPUTED`, with both notes and names. Each action needs a note and a confirmation
  that says what happens to the stock:
  - "Cancel: the store was wrong", `resolve-cancel`: the full quantity goes back to the sender.
  - "Confirm: the mess was wrong", `resolve-confirm`: the full quantity goes to the receiver. (For a return, the words "store" and
    "mess" change places.)
  - "Lost on the way", `resolve-loss`, only for issues: ask for the received quantity (0 is allowed). It sends a `request_id`.
- **Entries:** the Admin can make every kind of entry, for the store or a mess, also with a date older than 3 days; then the note is
  required. For returns, consumption, wastage and adjustments always send `mess`, with `null` for the store.
- **Reports:** one page component for the five reports. The address holds the filters, so a reload keeps them. Draw the table from
  `sections` and `columns`. Show the notes. Default dates: the first of this month to today.
- **Downloads:** "CSV", "Excel" and "PDF" call `download()` with the filters of the table on the screen, not of changed inputs. A plain
  link does not work, because the API needs the `Authorization` header. Release the object URL after the click.

## Tests
Use Vitest and Testing Library, with the `fakeClient` pattern of `App.test.jsx`. Wait for text with `findBy...`.
- `lib/`: the date at 00:30 and 23:30 India time, quantities, all error shapes.
- Navigation: each role sees only its links, and another role's address goes home (AC10).
- Receipt: "New item" keeps the typed rows (AC1). A double click sends one request. A failed save keeps the same `request_id`; a
  successful one makes a new one.
- Consumption: an item with an entry has no input; empty lines are not sent; a row error is at the right item.
- Dispute and every resolve action need a note. "Correct" is missing where it is not allowed.
- The temporary password is gone after the dialog closes.
- Reports: the download uses the filters of the shown table.

## Browser check (needed before the merge)
Run `seed_demo` (stage 5) on a local database **without real data**, then start both servers (README). Use a desktop width and 375 px.
1. Store Manager: record a receipt with a new item and a new unit, then issue 100 kg of rice to Demo Mess 1.
2. Mess Manager 1: accept one issue, dispute another, enter today's consumption, and correct it.
3. Mess Manager 2: open the address of an entry of Mess 1. It must say "not found" (AC6).
4. Admin: resolve a dispute as lost, look at the stock of both sides, open each report, download all three formats.
5. Each role: type the address of another role's page. Look for errors in the browser console.

## Done when
- AC1 is met with the receipt form, and AC5, AC6, AC10 and AC11 in the browser.
- Lint, tests and build pass, the browser check is done, and no text overflows at 375 px.
- The state file and the README describe the screens.

## Traps
- `react-hooks` lint v7 refuses `setState` directly in an effect. Derive "loading" from the data, as `useApiGet.js` does.
- Two parallel refresh calls end the session. `authClient.js` already shares one refresh; `download()` must use the same one.
- Balances are the stock **now**, not on the chosen date. Label the column "In stock now".
- Stopping `npm run dev` can leave Vite running on port 5173 on Windows. Check the port.
- React shows text safely. Never use `dangerouslySetInnerHTML`.
