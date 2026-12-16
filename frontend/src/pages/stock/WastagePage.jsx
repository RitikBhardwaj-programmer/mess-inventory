import { useState } from 'react';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import EntryRows from '../../components/EntryRows.jsx';
import { ErrorList, FieldError, LoadState, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import { earliestDate, today } from '../../lib/dates.js';
import { collectPageErrors } from '../../lib/errors.js';
import { checkQuantity, compareQuantity } from '../../lib/quantity.js';

function blankRow(key) {
  return { key, item: '', quantity: '', reason: '' };
}

export default function WastagePage({ embedded = false } = {}) {
  const { user, api } = useAuth();
  const isAdmin = user.role === 'ADMIN';
  const isMess = user.role === 'MESS_MANAGER';

  const [location, setLocation] = useState(() => (isMess ? String(user.mess) : 'store'));
  const [date, setDate] = useState(() => today());
  const [note, setNote] = useState('');
  const [rows, setRows] = useState(() => [blankRow(1)]);
  const [nextKey, setNextKey] = useState(2);
  const [localRowErrors, setLocalRowErrors] = useState({});
  const [notice, setNotice] = useState('');
  const [requestId, setRequestId] = useState(() => crypto.randomUUID());

  const action = useAction();
  const messesState = useApiGet(isAdmin ? '/api/messes/' : null);
  const itemsState = useApiGet('/api/items/');

  const balancePath = isMess
    ? `/api/stock/balances/messes/${user.mess}/`
    : location === 'store'
      ? '/api/stock/balances/store/'
      : `/api/stock/balances/messes/${location}/`;
  const balancesState = useApiGet(balancePath);

  const stockMap = new Map(
    (balancesState.data || []).map((row) => [String(row.item), row.balance]),
  );
  const items = (itemsState.data || []).filter(
    (i) => i.is_active || compareQuantity(stockMap.get(String(i.id)) ?? '0', '0') > 0,
  );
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
      if (!row.reason.trim()) err.reason = ['Enter a reason.'];
      if (Object.keys(err).length > 0) clientErrors[idx] = err;
    });
    if (Object.keys(clientErrors).length > 0) {
      setLocalRowErrors(clientErrors);
      return;
    }
    setLocalRowErrors({});

    const body = {
      request_id: requestId,
      date,
      note: note.trim(),
      rows: rows.map((r) => ({
        item: Number(r.item),
        quantity: r.quantity.trim(),
        reason: r.reason.trim(),
      })),
    };
    if (isAdmin) {
      body.mess = location === 'store' ? null : Number(location);
    }

    let saved = null;
    const ok = await action.run(async () => {
      saved = await api('/api/stock/wastage/', { method: 'POST', body });
    });

    if (ok && saved) {
      setRequestId(crypto.randomUUID());
      setNote('');
      setRows([blankRow(nextKey)]);
      setNextKey((k) => k + 1);
      balancesState.reload();
      setNotice(`Saved wastage (${saved.movements.length} row(s)).`);
    }
  }

  const mergedRowErrors = { ...action.rowErrors, ...localRowErrors };
  const pageErrors = collectPageErrors(action.errors, action.fieldErrors, ['mess', 'date', 'note']);

  const prereqError = messesState.error || itemsState.error || balancesState.error;

  const content = (
    <>
      <Notice>{notice}</Notice>
      <LoadState
        loading={false}
        error={prereqError}
        onRetry={() => {
          if (isAdmin) messesState.reload();
          itemsState.reload();
          balancesState.reload();
        }}
      >
        <form onSubmit={submit}>
          <div className="form-grid">
            {isAdmin && (
              <label>
                Location
                <select value={location} onChange={(e) => setLocation(e.target.value)}>
                  <option value="store">Store</option>
                  {(messesState.data || []).map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                      {m.is_active ? '' : ' (inactive)'}
                    </option>
                  ))}
                </select>
                <FieldError messages={action.fieldErrors.mess} />
              </label>
            )}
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
              <FieldError messages={action.fieldErrors.date} />
            </label>
            <label>
              Note {isAdmin ? '(required if older than 3 days)' : '(optional)'}
              <input
                type="text"
                maxLength={500}
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <FieldError messages={action.fieldErrors.note} />
            </label>
          </div>

          <EntryRows
            rows={rows}
            items={items}
            stockMap={stockMap}
            showReason
            rowErrors={mergedRowErrors}
            onChangeRow={changeRow}
            onAddRow={addRow}
            onRemoveRow={removeRow}
          />

          <ErrorList messages={pageErrors} />
          <button type="submit" disabled={action.busy}>
            Save wastage
          </button>
        </form>
      </LoadState>
    </>
  );

  return embedded ? content : <PageFrame title="Record wastage">{content}</PageFrame>;
}
