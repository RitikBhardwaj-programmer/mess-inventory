import { FieldError } from './Messages.jsx';
import { formatQuantity } from '../lib/quantity.js';

export default function EntryRows({
  rows,
  items,
  stockMap = null,
  showReason = false,
  showDirection = false,
  rowErrors = {},
  busy = false,
  onChangeRow,
  onAddRow,
  onRemoveRow,
  extraActions = null,
}) {
  const itemsById = new Map(items.map((item) => [String(item.id), item]));

  return (
    <div className="entry-rows">
      <div className="row-head">
        <h2>Items</h2>
        <div className="actions">
          {extraActions}
          <button type="button" className="btn-secondary" onClick={onAddRow}>
            Add row
          </button>
        </div>
      </div>

      {rows.map((row, idx) => {
        const selected = itemsById.get(String(row.item));
        const unitLabel = selected ? selected.unit_code : '—';
        const stockQty =
          stockMap && selected ? formatQuantity(stockMap.get(String(selected.id)) ?? '0') : null;
        const errs = rowErrors[idx] || {};

        return (
          <div key={row.key ?? idx} className="row-card">
            <div className="row-fields">
              <label>
                Item (row {idx + 1})
                <select
                  value={row.item}
                  onChange={(e) => onChangeRow(idx, { item: e.target.value })}
                  required
                >
                  <option value="">Choose an item</option>
                  {items.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} ({item.unit_code})
                    </option>
                  ))}
                </select>
                <FieldError messages={errs.item} />
              </label>

              <label>
                Quantity ({unitLabel})
                <input
                  type="text"
                  inputMode="decimal"
                  required
                  value={row.quantity}
                  onChange={(e) => onChangeRow(idx, { quantity: e.target.value })}
                />
                {stockQty !== null && (
                  <span className="meta">
                    In stock now: {stockQty} {unitLabel}
                  </span>
                )}
                <FieldError messages={errs.quantity} />
              </label>

              {showDirection && (
                <label>
                  Direction (row {idx + 1})
                  <select
                    value={row.direction}
                    onChange={(e) => onChangeRow(idx, { direction: e.target.value })}
                    required
                  >
                    <option value="INCREASE">Increase</option>
                    <option value="DECREASE">Decrease</option>
                  </select>
                  <FieldError messages={errs.direction} />
                </label>
              )}

              {showReason && (
                <label>
                  Reason (row {idx + 1})
                  <input
                    type="text"
                    maxLength={200}
                    required
                    value={row.reason}
                    onChange={(e) => onChangeRow(idx, { reason: e.target.value })}
                  />
                  <FieldError messages={errs.reason} />
                </label>
              )}
            </div>

            <div className="row-remove">
              <button
                type="button"
                className="btn-secondary"
                disabled={busy || rows.length <= 1}
                onClick={() => onRemoveRow(idx)}
              >
                Remove
              </button>
            </div>
            <FieldError messages={errs._row} />
          </div>
        );
      })}
    </div>
  );
}
