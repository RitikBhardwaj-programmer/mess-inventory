import { useState } from 'react';
import { useAction } from '../api/useAction.js';
import { useApiGet } from '../api/useApiGet.js';
import { useAuth } from '../auth/AuthContext.jsx';
import { earliestDate, today } from '../lib/dates.js';
import { collectPageErrors } from '../lib/errors.js';
import { formatQuantity } from '../lib/quantity.js';
import ConfirmDialog from './ConfirmDialog.jsx';
import { ErrorList, FieldError } from './Messages.jsx';

export function canCorrectMovement(user, movement) {
  if (!movement || movement.type === 'REVERSAL' || movement.reversed_by) return false;
  if ((movement.type === 'ISSUE' || movement.type === 'RETURN') && movement.status !== 'ACCEPTED') {
    return false;
  }
  if (user.role === 'ADMIN') return true;
  if (user.role === 'STORE_MANAGER') {
    return movement.mess === null && movement.disputed_issue === null;
  }
  return movement.type === 'CONSUME' || movement.type === 'WASTE';
}

export default function CorrectDialog({ open, movement, onClose, onSaved }) {
  const { user, api } = useAuth();
  const action = useAction();

  const itemsState = useApiGet(open ? '/api/items/' : null);
  const vendorsState = useApiGet(open && movement?.type === 'RECEIPT' ? '/api/vendors/' : null);
  const messesState = useApiGet(open && movement?.type === 'ISSUE' ? '/api/messes/' : null);

  const [requestId, setRequestId] = useState(() => crypto.randomUUID());
  const [mode, setMode] = useState('change');
  const [reason, setReason] = useState('');
  const [note, setNote] = useState('');
  const [fields, setFields] = useState(() => ({
    item: movement ? String(movement.item) : '',
    quantity: movement ? formatQuantity(movement.quantity) : '',
    date: movement ? movement.date : today(),
    vendor: movement?.vendor ? String(movement.vendor) : '',
    invoice_no: movement?.invoice_no || '',
    mess: movement?.mess ? String(movement.mess) : '',
    direction: movement?.direction || 'INCREASE',
    row_reason: movement?.reason || '',
  }));

  if (!movement) return null;

  const items = (itemsState.data || []).filter((i) => i.is_active || i.id === movement.item);
  const vendors = (vendorsState.data || []).filter((v) => v.is_active || v.id === movement.vendor);
  const messes = (messesState.data || []).filter((m) => m.is_active || m.id === movement.mess);

  async function submit(event) {
    event.preventDefault();
    let replacement = null;
    if (mode === 'change') {
      replacement = {};
      if (Number(fields.item) !== movement.item) replacement.item = Number(fields.item);
      if (fields.quantity.trim() !== formatQuantity(movement.quantity)) {
        replacement.quantity = fields.quantity.trim();
      }
      if (fields.date !== movement.date) replacement.date = fields.date;
      if (movement.type === 'RECEIPT') {
        if (Number(fields.vendor) !== movement.vendor) replacement.vendor = Number(fields.vendor);
        if (fields.invoice_no.trim() !== (movement.invoice_no || '')) {
          replacement.invoice_no = fields.invoice_no.trim();
        }
      }
      if (movement.type === 'ISSUE' && Number(fields.mess) !== movement.mess) {
        replacement.mess = Number(fields.mess);
      }
      if (movement.type === 'ADJUST' && fields.direction !== movement.direction) {
        replacement.direction = fields.direction;
      }
      if (
        (movement.type === 'WASTE' || movement.type === 'ADJUST') &&
        fields.row_reason.trim() !== (movement.reason || '')
      ) {
        replacement.reason = fields.row_reason.trim();
      }
    }

    let result = null;
    const ok = await action.run(async () => {
      result = await api(`/api/stock/movements/${movement.id}/correct/`, {
        method: 'POST',
        body: {
          request_id: requestId,
          reason: reason.trim(),
          note: note.trim(),
          replacement,
        },
      });
    });

    if (ok && result) {
      setRequestId(crypto.randomUUID());
      onSaved(result.movements);
    }
  }

  const pageErrors = collectPageErrors(action.errors, action.fieldErrors, [
    'reason',
    'note',
    'replacement.item',
    'replacement.quantity',
    'replacement.date',
    'replacement.vendor',
    'replacement.invoice_no',
    'replacement.mess',
    'replacement.direction',
    'replacement.reason',
  ]);

  return (
    <ConfirmDialog open={open} title={`Correct entry #${movement.id}`} onClose={onClose}>
      <p className="meta">The old entry stays in the history. A new entry replaces it.</p>
      <p>
        Current: <strong>{movement.item_name}</strong> — {formatQuantity(movement.quantity)}{' '}
        {movement.unit_code} on {movement.date}
        {movement.mess_name ? ` (${movement.mess_name})` : ''}
      </p>

      <form onSubmit={submit}>
        <div className="actions" style={{ marginBottom: '12px' }}>
          <label>
            <input
              type="radio"
              name="correct-mode"
              checked={mode === 'change'}
              onChange={() => setMode('change')}
            />{' '}
            Change it
          </label>
          <label>
            <input
              type="radio"
              name="correct-mode"
              checked={mode === 'remove'}
              onChange={() => setMode('remove')}
            />{' '}
            Remove this entry
          </label>
        </div>

        {mode === 'change' && (
          <div className="form-grid">
            <label>
              Item
              <select
                value={fields.item}
                onChange={(e) => setFields({ ...fields, item: e.target.value })}
              >
                {items.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name} ({item.unit_code})
                  </option>
                ))}
              </select>
              <FieldError messages={action.fieldErrors['replacement.item']} />
            </label>
            <label>
              Quantity
              <input
                type="text"
                inputMode="decimal"
                required
                value={fields.quantity}
                onChange={(e) => setFields({ ...fields, quantity: e.target.value })}
              />
              <FieldError messages={action.fieldErrors['replacement.quantity']} />
            </label>
            <label>
              Date
              <input
                type="date"
                min={earliestDate(user.role)}
                max={today()}
                required
                value={fields.date}
                onChange={(e) => setFields({ ...fields, date: e.target.value })}
              />
              <FieldError messages={action.fieldErrors['replacement.date']} />
            </label>

            {movement.type === 'RECEIPT' && (
              <>
                <label>
                  Vendor
                  <select
                    value={fields.vendor}
                    onChange={(e) => setFields({ ...fields, vendor: e.target.value })}
                  >
                    {vendors.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.name}
                      </option>
                    ))}
                  </select>
                  <FieldError messages={action.fieldErrors['replacement.vendor']} />
                </label>
                <label>
                  Invoice number
                  <input
                    type="text"
                    maxLength={50}
                    value={fields.invoice_no}
                    onChange={(e) => setFields({ ...fields, invoice_no: e.target.value })}
                  />
                  <FieldError messages={action.fieldErrors['replacement.invoice_no']} />
                </label>
              </>
            )}

            {movement.type === 'ISSUE' && (
              <label>
                Mess
                <select
                  value={fields.mess}
                  onChange={(e) => setFields({ ...fields, mess: e.target.value })}
                >
                  {messes.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
                <FieldError messages={action.fieldErrors['replacement.mess']} />
              </label>
            )}

            {movement.type === 'ADJUST' && (
              <label>
                Direction
                <select
                  value={fields.direction}
                  onChange={(e) => setFields({ ...fields, direction: e.target.value })}
                >
                  <option value="INCREASE">Increase</option>
                  <option value="DECREASE">Decrease</option>
                </select>
                <FieldError messages={action.fieldErrors['replacement.direction']} />
              </label>
            )}

            {(movement.type === 'WASTE' || movement.type === 'ADJUST') && (
              <label>
                Entry reason
                <input
                  type="text"
                  maxLength={200}
                  required
                  value={fields.row_reason}
                  onChange={(e) => setFields({ ...fields, row_reason: e.target.value })}
                />
                <FieldError messages={action.fieldErrors['replacement.reason']} />
              </label>
            )}
          </div>
        )}

        <label>
          Correction reason
          <input
            type="text"
            maxLength={200}
            required
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
          <FieldError messages={action.fieldErrors.reason} />
        </label>
        <label>
          Note (required by Admin for dates older than 3 days)
          <input
            type="text"
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <FieldError messages={action.fieldErrors.note} />
        </label>

        <ErrorList messages={pageErrors} />
        <div className="actions">
          <button type="submit" disabled={action.busy}>
            Save correction
          </button>
        </div>
      </form>
    </ConfirmDialog>
  );
}
