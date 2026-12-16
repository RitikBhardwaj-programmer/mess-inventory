import { useState } from 'react';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import EntryRows from '../../components/EntryRows.jsx';
import { ErrorList, FieldError, LoadState, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import { earliestDate, today } from '../../lib/dates.js';
import { collectPageErrors } from '../../lib/errors.js';
import { checkQuantity } from '../../lib/quantity.js';

function blankRow(key) {
  return { key, item: '', quantity: '' };
}

export default function IssuePage({ embedded = false } = {}) {
  const { user, api } = useAuth();
  const messesState = useApiGet('/api/messes/?is_active=true');
  const itemsState = useApiGet('/api/items/?is_active=true');
  const balancesState = useApiGet('/api/stock/balances/store/');
  const action = useAction();

  const [requestId, setRequestId] = useState(() => crypto.randomUUID());
  const [mess, setMess] = useState('');
  const [date, setDate] = useState(() => today());
  const [note, setNote] = useState('');
  const [rows, setRows] = useState(() => [blankRow(1)]);
  const [nextKey, setNextKey] = useState(2);
  const [localRowErrors, setLocalRowErrors] = useState({});
  const [notice, setNotice] = useState('');

  const messes = messesState.data || [];
  const items = itemsState.data || [];
  const itemsById = new Map(items.map((item) => [String(item.id), item]));
  const stockMap = new Map(
    (balancesState.data || []).map((row) => [String(row.item), row.balance]),
  );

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
      if (Object.keys(err).length > 0) clientErrors[idx] = err;
    });
    if (Object.keys(clientErrors).length > 0) {
      setLocalRowErrors(clientErrors);
      return;
    }
    setLocalRowErrors({});

    let saved = null;
    const ok = await action.run(async () => {
      saved = await api('/api/stock/issues/', {
        method: 'POST',
        body: {
          request_id: requestId,
          mess: Number(mess),
          date,
          note: note.trim(),
          rows: rows.map((r) => ({ item: Number(r.item), quantity: r.quantity.trim() })),
        },
      });
    });

    if (ok && saved) {
      setRequestId(crypto.randomUUID());
      setNote('');
      setRows([blankRow(nextKey)]);
      setNextKey((k) => k + 1);
      balancesState.reload();
      setNotice(
        `Saved issue (${saved.movements.length} row(s)). It stays Pending until the Mess Manager accepts.`,
      );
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
          messesState.reload();
          itemsState.reload();
          balancesState.reload();
        }}
      >
        <form onSubmit={submit}>
          <div className="form-grid">
            <label>
              Mess
              <select required value={mess} onChange={(e) => setMess(e.target.value)}>
                <option value="">Choose a mess</option>
                {messes.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
              <FieldError messages={action.fieldErrors.mess} />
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
              <FieldError messages={action.fieldErrors.date} />
            </label>
            <label>
              Note {user.role === 'ADMIN' ? '(required if older than 3 days)' : '(optional)'}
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
            rowErrors={mergedRowErrors}
            onChangeRow={changeRow}
            onAddRow={addRow}
            onRemoveRow={removeRow}
          />

          <ErrorList messages={pageErrors} />
          <button type="submit" disabled={action.busy}>
            Save issue
          </button>
        </form>
      </LoadState>
    </>
  );

  return embedded ? content : <PageFrame title="Issue to a mess">{content}</PageFrame>;
}
