import { useState } from 'react';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import EntryRows from '../../components/EntryRows.jsx';
import { ErrorList, FieldError, LoadState, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import { BILL_ACCEPT, billUrl, checkBillFile } from '../../lib/bills.js';
import { earliestDate, today } from '../../lib/dates.js';
import { collectPageErrors } from '../../lib/errors.js';
import { checkQuantity } from '../../lib/quantity.js';

function blankRow(key) {
  return { key, item: '', quantity: '' };
}

export default function ReceiptPage() {
  const { user, api } = useAuth();
  const vendorsState = useApiGet('/api/vendors/?is_active=true');
  const itemsState = useApiGet('/api/items/?is_active=true');

  const saveAction = useAction();
  const billAction = useAction();

  const [vendor, setVendor] = useState('');
  const [date, setDate] = useState(() => today());
  const [invoiceNo, setInvoiceNo] = useState('');
  const [note, setNote] = useState('');
  const [rows, setRows] = useState(() => [blankRow(1)]);
  const [nextKey, setNextKey] = useState(2);
  const [notice, setNotice] = useState('');
  const [billFile, setBillFile] = useState(null);
  const [billError, setBillError] = useState('');
  // A new key empties the file input after a save.
  const [billInputKey, setBillInputKey] = useState(0);

  const items = itemsState.data || [];
  const vendors = vendorsState.data || [];
  const itemsById = new Map(items.map((item) => [String(item.id), item]));

  function changeRow(idx, patch) {
    setRows((old) => old.map((r, i) => (i === idx ? { ...r, ...patch } : r)));
    saveAction.clearRow(idx);
  }

  function addRow() {
    setRows((old) => [...old, blankRow(nextKey)]);
    setNextKey((k) => k + 1);
  }

  function removeRow(idx) {
    setRows((old) => (old.length <= 1 ? old : old.filter((_, i) => i !== idx)));
    saveAction.removeRow(idx);
  }

  function chooseBill(event) {
    const file = event.target.files?.[0] || null;
    const message = file ? checkBillFile(file) : '';
    setBillError(message);
    setBillFile(message ? null : file);
  }

  async function submit(event) {
    event.preventDefault();
    setNotice('');
    billAction.clear();

    const clientErrors = {};
    rows.forEach((row, idx) => {
      const err = {};
      if (!row.item) err.item = ['Choose an item.'];
      const selected = itemsById.get(String(row.item));
      const qtyMsg = checkQuantity(row.quantity, {
        allowsDecimal: selected ? selected.allows_decimal : true,
      });
      if (qtyMsg) err.quantity = [qtyMsg];
      if (Object.keys(err).length > 0) clientErrors[idx] = err;
    });
    if (Object.keys(clientErrors).length > 0) {
      saveAction.showRowErrors(clientErrors);
      return;
    }
    if (billError) return;

    let saved = null;
    const ok = await saveAction.run(async () => {
      saved = await api('/api/stock/receipts/', {
        method: 'POST',
        body: {
          request_id: saveAction.requestId(),
          vendor: Number(vendor),
          date,
          invoice_no: invoiceNo.trim(),
          note: note.trim(),
          rows: rows.map((r) => ({ item: Number(r.item), quantity: r.quantity.trim() })),
        },
      });
    });
    if (!ok || !saved) return;

    // The receipt is saved first; the bill belongs to the whole save, so to its first row.
    let billText = '';
    if (billFile) {
      const form = new FormData();
      form.append('file', billFile);
      const attached = await billAction.run(() =>
        api(billUrl(saved.movements[0].id), { method: 'POST', body: form }),
      );
      billText = attached
        ? ' Bill attached.'
        : ' The bill was not attached: open the receipt in History and attach it there.';
    }

    setInvoiceNo('');
    setNote('');
    setRows([blankRow(nextKey)]);
    setNextKey((k) => k + 1);
    setBillFile(null);
    setBillInputKey((k) => k + 1);
    setNotice(`Saved receipt (${saved.movements.length} row(s)).${billText}`);
  }

  const pageErrors = collectPageErrors(saveAction.errors, saveAction.fieldErrors, [
    'vendor',
    'date',
    'invoice_no',
    'note',
  ]);

  return (
    <PageFrame title="Record receipt">
      <Notice>{notice}</Notice>
      <ErrorList messages={collectPageErrors(billAction.errors, billAction.fieldErrors)} />
      <LoadState
        loading={false}
        error={vendorsState.error || itemsState.error}
        onRetry={() => {
          vendorsState.reload();
          itemsState.reload();
        }}
      >
        <form onSubmit={submit}>
          <div className="form-grid">
            <label>
              Vendor
              <select required value={vendor} onChange={(e) => setVendor(e.target.value)}>
                <option value="">Choose a vendor</option>
                {vendors.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                  </option>
                ))}
              </select>
              <FieldError messages={saveAction.fieldErrors.vendor} />
            </label>
            <label>
              Date
              <input
                type="date"
                min={earliestDate(user.role)}
                max={today()}
                required
                value={date}
                onChange={(e) => setDate(e.target.value)}
              />
              <FieldError messages={saveAction.fieldErrors.date} />
            </label>
            <label>
              Invoice number (optional)
              <input
                type="text"
                maxLength={50}
                value={invoiceNo}
                onChange={(e) => setInvoiceNo(e.target.value)}
              />
              <FieldError messages={saveAction.fieldErrors.invoice_no} />
            </label>
            <label>
              Note (optional)
              <input
                type="text"
                maxLength={500}
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <FieldError messages={saveAction.fieldErrors.note} />
            </label>
            <label>
              Vendor bill or challan (optional, PDF/JPG/PNG, max 2 MB)
              <input key={billInputKey} type="file" accept={BILL_ACCEPT} onChange={chooseBill} />
              <FieldError messages={billError ? [billError] : []} />
            </label>
          </div>

          <EntryRows
            rows={rows}
            items={items}
            rowErrors={saveAction.rowErrors}
            busy={saveAction.busy || billAction.busy}
            onChangeRow={changeRow}
            onAddRow={addRow}
            onRemoveRow={removeRow}
          />
          <p className="meta">Item missing from the list? Ask the Admin to add it.</p>

          <ErrorList messages={pageErrors} />
          <button type="submit" disabled={saveAction.busy || billAction.busy}>
            Save receipt
          </button>
        </form>
      </LoadState>
    </PageFrame>
  );
}
