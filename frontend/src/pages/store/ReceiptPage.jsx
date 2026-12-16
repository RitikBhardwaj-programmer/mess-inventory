import { useState } from 'react';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import EntryRows from '../../components/EntryRows.jsx';
import { ErrorList, FieldError, LoadState, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import { earliestDate, today } from '../../lib/dates.js';
import { collectPageErrors } from '../../lib/errors.js';
import { checkQuantity } from '../../lib/quantity.js';

function blankRow(key) {
  return { key, item: '', quantity: '' };
}

export default function ReceiptPage({ embedded = false } = {}) {
  const { user, api } = useAuth();
  const vendorsState = useApiGet('/api/vendors/?is_active=true');
  const itemsState = useApiGet('/api/items/?is_active=true');
  const categoriesState = useApiGet('/api/categories/');
  const unitsState = useApiGet('/api/units/');

  const saveAction = useAction();
  const newItemAction = useAction();

  const [requestId, setRequestId] = useState(() => crypto.randomUUID());
  const [vendor, setVendor] = useState('');
  const [date, setDate] = useState(() => today());
  const [invoiceNo, setInvoiceNo] = useState('');
  const [note, setNote] = useState('');
  const [rows, setRows] = useState(() => [blankRow(1)]);
  const [nextKey, setNextKey] = useState(2);
  const [localRowErrors, setLocalRowErrors] = useState({});
  const [notice, setNotice] = useState('');

  const [newItemOpen, setNewItemOpen] = useState(false);
  const [extraItems, setExtraItems] = useState([]);
  const [newItemForm, setNewItemForm] = useState({
    name: '',
    category: '',
    unit: '',
    reorder_level: '',
  });

  const vendors = vendorsState.data || [];
  const fetchedItems = itemsState.data || [];
  const fetchedIds = new Set(fetchedItems.map((item) => item.id));
  const items = [...fetchedItems, ...extraItems.filter((item) => !fetchedIds.has(item.id))];
  const categories = categoriesState.data || [];
  const units = unitsState.data || [];
  const itemsById = new Map(items.map((item) => [String(item.id), item]));

  function changeRow(idx, patch) {
    setRows((old) => old.map((r, i) => (i === idx ? { ...r, ...patch } : r)));
    setLocalRowErrors((old) => {
      if (!old[idx]) return old;
      const copy = { ...old };
      delete copy[idx];
      return copy;
    });
  }

  function addRow() {
    setRows((old) => [...old, blankRow(nextKey)]);
    setNextKey((k) => k + 1);
  }

  function removeRow(idx) {
    setRows((old) => (old.length <= 1 ? old : old.filter((_, i) => i !== idx)));
  }

  function openNewItem() {
    newItemAction.clear();
    setNewItemForm({
      name: '',
      category: categories[0] ? String(categories[0].id) : '',
      unit: units[0] ? String(units[0].id) : '',
      reorder_level: '',
    });
    setNewItemOpen(true);
  }

  async function saveNewItem(event) {
    event.preventDefault();
    let created = null;
    const ok = await newItemAction.run(async () => {
      created = await api('/api/items/', {
        method: 'POST',
        body: {
          name: newItemForm.name.trim(),
          category: Number(newItemForm.category),
          unit: Number(newItemForm.unit),
          reorder_level:
            newItemForm.reorder_level.trim() === '' ? null : newItemForm.reorder_level.trim(),
          is_active: true,
        },
      });
    });
    if (ok && created) {
      setNewItemOpen(false);
      setExtraItems((old) => [...old, created]);
      itemsState.reload();
      const createdId = String(created.id);
      const emptyIdx = rows.findIndex((r) => !r.item);
      if (emptyIdx >= 0) {
        changeRow(emptyIdx, { item: createdId });
      } else {
        setRows((old) => [...old, { key: nextKey, item: createdId, quantity: '' }]);
        setNextKey((k) => k + 1);
      }
      setNotice(`Added item ${created.name} (${created.unit_code}).`);
    }
  }

  async function submit(event) {
    event.preventDefault();
    setNotice('');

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
      setLocalRowErrors(clientErrors);
      return;
    }
    setLocalRowErrors({});

    let saved = null;
    const ok = await saveAction.run(async () => {
      saved = await api('/api/stock/receipts/', {
        method: 'POST',
        body: {
          request_id: requestId,
          vendor: Number(vendor),
          date,
          invoice_no: invoiceNo.trim(),
          note: note.trim(),
          rows: rows.map((r) => ({ item: Number(r.item), quantity: r.quantity.trim() })),
        },
      });
    });

    if (ok && saved) {
      setRequestId(crypto.randomUUID());
      setInvoiceNo('');
      setNote('');
      setRows([blankRow(nextKey)]);
      setNextKey((k) => k + 1);
      setNotice(`Saved receipt (${saved.movements.length} row(s)).`);
    }
  }

  const mergedRowErrors = { ...saveAction.rowErrors, ...localRowErrors };
  const pageErrors = collectPageErrors(saveAction.errors, saveAction.fieldErrors, [
    'vendor',
    'date',
    'invoice_no',
    'note',
  ]);

  const prereqError =
    vendorsState.error || itemsState.error || categoriesState.error || unitsState.error;

  const content = (
    <>
      <Notice>{notice}</Notice>
      <LoadState
        loading={false}
        error={prereqError}
        onRetry={() => {
          vendorsState.reload();
          itemsState.reload();
          categoriesState.reload();
          unitsState.reload();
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
              Note {user.role === 'ADMIN' ? '(required if older than 3 days)' : '(optional)'}
              <input
                type="text"
                maxLength={500}
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <FieldError messages={saveAction.fieldErrors.note} />
            </label>
          </div>

          <EntryRows
            rows={rows}
            items={items}
            rowErrors={mergedRowErrors}
            onChangeRow={changeRow}
            onAddRow={addRow}
            onRemoveRow={removeRow}
            extraActions={
              <button type="button" className="btn-secondary" onClick={openNewItem}>
                New item
              </button>
            }
          />

          <ErrorList messages={pageErrors} />
          <button type="submit" disabled={saveAction.busy}>
            Save receipt
          </button>
        </form>
      </LoadState>

      <ConfirmDialog open={newItemOpen} title="New item" onClose={() => setNewItemOpen(false)}>
        <form onSubmit={saveNewItem}>
          <label>
            Name
            <input
              type="text"
              maxLength={150}
              required
              value={newItemForm.name}
              onChange={(e) => setNewItemForm({ ...newItemForm, name: e.target.value })}
            />
            <FieldError messages={newItemAction.fieldErrors.name} />
          </label>
          <label>
            Category
            <select
              required
              value={newItemForm.category}
              onChange={(e) => setNewItemForm({ ...newItemForm, category: e.target.value })}
            >
              <option value="">Choose a category</option>
              {categories.map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {cat.name}
                </option>
              ))}
            </select>
            <FieldError messages={newItemAction.fieldErrors.category} />
          </label>
          <label>
            Unit
            <select
              required
              value={newItemForm.unit}
              onChange={(e) => setNewItemForm({ ...newItemForm, unit: e.target.value })}
            >
              <option value="">Choose a unit</option>
              {units.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.code} ({u.name})
                </option>
              ))}
            </select>
            <FieldError messages={newItemAction.fieldErrors.unit} />
          </label>
          <label>
            Reorder level (optional)
            <input
              type="text"
              inputMode="decimal"
              value={newItemForm.reorder_level}
              onChange={(e) => setNewItemForm({ ...newItemForm, reorder_level: e.target.value })}
            />
            <FieldError messages={newItemAction.fieldErrors.reorder_level} />
          </label>
          <ErrorList
            messages={collectPageErrors(newItemAction.errors, newItemAction.fieldErrors, [
              'name',
              'category',
              'unit',
              'reorder_level',
            ])}
          />
          <button type="submit" disabled={newItemAction.busy}>
            Create item
          </button>
        </form>
      </ConfirmDialog>
    </>
  );

  return embedded ? content : <PageFrame title="Record receipt">{content}</PageFrame>;
}
