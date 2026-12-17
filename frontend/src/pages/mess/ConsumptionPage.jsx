import { useState } from 'react';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import CorrectDialog from '../../components/CorrectDialog.jsx';
import { ErrorList, FieldError, LoadState, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import { earliestDate, today } from '../../lib/dates.js';
import { collectPageErrors } from '../../lib/errors.js';
import { checkQuantity, formatQuantity } from '../../lib/quantity.js';

function isZeroText(raw) {
  const text = raw.trim();
  if (!text) return true;
  return /^0+(?:\.0+)?$/.test(text);
}

export default function ConsumptionPage({ embedded = false } = {}) {
  const { user, api } = useAuth();
  const isAdmin = user.role === 'ADMIN';

  const messesState = useApiGet(isAdmin ? '/api/messes/' : null);
  const messes = messesState.data || [];

  const [selectedMess, setSelectedMess] = useState(() => (isAdmin ? '' : String(user.mess)));
  const messId = isAdmin
    ? selectedMess || (messes[0] ? String(messes[0].id) : '')
    : String(user.mess);

  const [date, setDate] = useState(() => today());
  const [note, setNote] = useState('');
  const [quantities, setQuantities] = useState({});
  const [localItemErrors, setLocalItemErrors] = useState({});
  const [sentItemIds, setSentItemIds] = useState([]);
  const [correctTarget, setCorrectTarget] = useState(null);
  const [notice, setNotice] = useState('');

  const balancesState = useApiGet(
    messId ? `/api/stock/balances/messes/${messId}/?in_stock=true` : null,
  );
  const consumeParams = new URLSearchParams({ type: 'CONSUME', date_from: date, date_to: date });
  if (isAdmin && messId) consumeParams.set('mess', messId);
  const existingState = useApiGet(
    messId ? `/api/stock/movements/?${consumeParams.toString()}` : null,
    { allPages: true },
  );

  const action = useAction();

  const stockRows = balancesState.data || [];
  const existingByItem = new Map();
  (existingState.data?.results || []).forEach((row) => {
    if (!row.reversed_by) existingByItem.set(row.item, row);
  });

  // Merge in-stock items with items that already have an active entry on this date.
  const lineMap = new Map();
  stockRows.forEach((b) => {
    lineMap.set(b.item, {
      item: b.item,
      item_name: b.item_name,
      unit_code: b.unit_code,
      allows_decimal: b.allows_decimal,
      balance: b.balance,
      existing: existingByItem.get(b.item) || null,
    });
  });
  existingByItem.forEach((m, itemId) => {
    if (!lineMap.has(itemId)) {
      lineMap.set(itemId, {
        item: itemId,
        item_name: m.item_name,
        unit_code: m.unit_code,
        allows_decimal: true,
        balance: '0',
        existing: m,
      });
    }
  });
  const lines = Array.from(lineMap.values()).sort((a, b) => a.item_name.localeCompare(b.item_name));

  // Map server rowErrors (indexed by submitted non-empty rows) back to item ids.
  const serverErrorByItem = {};
  Object.entries(action.rowErrors).forEach(([idxStr, errMap]) => {
    const itemId = sentItemIds[Number(idxStr)];
    if (itemId !== undefined) {
      serverErrorByItem[itemId] = [
        ...(errMap.quantity || []),
        ...(errMap.item || []),
        ...(errMap._row || []),
      ];
    }
  });

  function setQty(itemId, val) {
    setQuantities((old) => ({ ...old, [itemId]: val }));
    setLocalItemErrors((old) => {
      if (!old[itemId]) return old;
      const copy = { ...old };
      delete copy[itemId];
      return copy;
    });
    action.clearRow(sentItemIds.indexOf(itemId));
  }

  async function submit(event) {
    event.preventDefault();
    setNotice('');

    const toSend = [];
    const clientErrors = {};

    lines.forEach((line) => {
      if (line.existing) return;
      const raw = quantities[line.item] ?? '';
      if (isZeroText(raw)) return;
      const msg = checkQuantity(raw, { allowsDecimal: line.allows_decimal });
      if (msg) {
        clientErrors[line.item] = [msg];
      } else {
        toSend.push({ item: line.item, quantity: raw.trim() });
      }
    });

    if (Object.keys(clientErrors).length > 0) {
      setLocalItemErrors(clientErrors);
      return;
    }
    setLocalItemErrors({});

    if (toSend.length === 0) {
      setLocalItemErrors({});
      setNotice('Enter at least one quantity above 0 before saving.');
      return;
    }

    setSentItemIds(toSend.map((r) => r.item));
    const body = {
      request_id: action.requestId(),
      date,
      note: note.trim(),
      rows: toSend,
    };
    if (isAdmin) body.mess = Number(messId);

    let saved = null;
    const ok = await action.run(async () => {
      saved = await api('/api/stock/consumption/', { method: 'POST', body });
    });

    if (ok && saved) {
      setQuantities((old) => {
        const next = { ...old };
        toSend.forEach((r) => {
          delete next[r.item];
        });
        return next;
      });
      setNote('');
      balancesState.reload();
      existingState.reload();
      setNotice(`Saved consumption (${saved.movements.length} item(s)).`);
    }
  }

  const loading = messesState.loading || balancesState.loading || existingState.loading;
  const loadError = messesState.error || balancesState.error || existingState.error;
  const pageErrors = collectPageErrors(action.errors, action.fieldErrors, ['mess', 'date', 'note']);

  const content = (
    <>
      <Notice>{notice}</Notice>
      <form onSubmit={submit}>
        <div className="form-grid">
          {isAdmin && (
            <label>
              Mess
              <select
                required
                value={messId}
                onChange={(e) => {
                  setSelectedMess(e.target.value);
                  setQuantities({});
                  setLocalItemErrors({});
                  action.clear();
                }}
              >
                {messes.length === 0 && <option value="">Choose a mess</option>}
                {messes.map((m) => (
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
              onChange={(e) => {
                setDate(e.target.value);
                setQuantities({});
                setLocalItemErrors({});
                action.clear();
              }}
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

        <p className="meta">
          Leave an item blank if it was not used on this date. Items already saved for {date} show
          their entry with Correct.
        </p>

        <LoadState
          loading={loading}
          error={loadError}
          onRetry={() => {
            if (isAdmin) messesState.reload();
            balancesState.reload();
            existingState.reload();
          }}
          empty={!loading && lines.length === 0}
          emptyText="No items in stock for this mess."
        >
          <div>
            {lines.map((line) => {
              const msgs = localItemErrors[line.item] || serverErrorByItem[line.item] || [];
              return (
                <div key={line.item} className="consume-line">
                  <div>
                    <strong>{line.item_name}</strong>
                    <div className="meta">
                      In stock now: {formatQuantity(line.balance)} {line.unit_code}
                    </div>
                  </div>
                  {line.existing ? (
                    <>
                      <div>
                        Entered: <strong>{formatQuantity(line.existing.quantity)}</strong>{' '}
                        {line.unit_code}
                      </div>
                      <div>
                        <button
                          type="button"
                          className="btn-secondary"
                          onClick={() => setCorrectTarget(line.existing)}
                        >
                          Correct
                        </button>
                      </div>
                    </>
                  ) : (
                    <>
                      <label style={{ marginBottom: 0 }}>
                        Used ({line.unit_code})
                        <input
                          type="text"
                          inputMode="decimal"
                          value={quantities[line.item] ?? ''}
                          onChange={(e) => setQty(line.item, e.target.value)}
                        />
                        <FieldError messages={msgs} />
                      </label>
                      <div />
                    </>
                  )}
                </div>
              );
            })}
          </div>
          <ErrorList messages={pageErrors} />
          {lines.some((l) => !l.existing) && (
            <div style={{ marginTop: '16px' }}>
              <button type="submit" disabled={action.busy}>
                Save consumption
              </button>
            </div>
          )}
        </LoadState>
      </form>

      <CorrectDialog
        key={correctTarget?.id || 'none'}
        open={correctTarget !== null}
        movement={correctTarget}
        onClose={() => setCorrectTarget(null)}
        onSaved={() => {
          setCorrectTarget(null);
          setNotice('Consumption entry corrected.');
          balancesState.reload();
          existingState.reload();
        }}
      />
    </>
  );

  return embedded ? content : <PageFrame title="Daily consumption">{content}</PageFrame>;
}
