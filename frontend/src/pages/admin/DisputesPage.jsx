import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import DataTable from '../../components/DataTable.jsx';
import { ErrorList, FieldError, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import Pager from '../../components/Pager.jsx';
import { collectPageErrors } from '../../lib/errors.js';
import { checkQuantity, formatQuantity } from '../../lib/quantity.js';

function disputeEvent(row) {
  return (
    (row.events || [])
      .slice()
      .reverse()
      .find((e) => e.to_status === 'DISPUTED') || null
  );
}

export default function DisputesPage() {
  const { api } = useAuth();
  const [page, setPage] = useState(1);
  const state = useApiGet(`/api/stock/movements/?status=DISPUTED&page=${page}`);
  const action = useAction();

  const [selected, setSelected] = useState(null); // { row, mode: 'cancel' | 'confirm' | 'loss' }
  const [note, setNote] = useState('');
  const [receivedQty, setReceivedQty] = useState('');
  const [qtyError, setQtyError] = useState('');
  const [requestId, setRequestId] = useState(() => crypto.randomUUID());
  const [notice, setNotice] = useState('');

  function openAction(row, mode) {
    action.clear();
    setNotice('');
    setSelected({ row, mode });
    setNote('');
    setReceivedQty('');
    setQtyError('');
  }

  async function submit(event) {
    event.preventDefault();
    const { row, mode } = selected;
    const base = row.type === 'ISSUE' ? 'issues' : 'returns';

    if (mode === 'loss') {
      const msg = checkQuantity(receivedQty, { allowZero: true });
      if (msg) {
        setQtyError(msg);
        return;
      }
      setQtyError('');
      let saved = null;
      const ok = await action.run(async () => {
        saved = await api(`/api/stock/issues/${row.id}/resolve-loss/`, {
          method: 'POST',
          body: {
            request_id: requestId,
            received_quantity: receivedQty.trim(),
            note: note.trim(),
          },
        });
      });
      if (ok && saved) {
        setRequestId(crypto.randomUUID());
        setSelected(null);
        setNotice(`Resolved issue #${row.id} as loss in transit.`);
        state.reload();
      }
      return;
    }

    const endpoint = mode === 'cancel' ? 'resolve-cancel' : 'resolve-confirm';
    const ok = await action.run(() =>
      api(`/api/stock/${base}/${row.id}/${endpoint}/`, {
        method: 'POST',
        body: { note: note.trim() },
      }),
    );
    if (ok) {
      setSelected(null);
      setNotice(
        mode === 'cancel'
          ? `Cancelled ${row.type.toLowerCase()} #${row.id}.`
          : `Confirmed ${row.type.toLowerCase()} #${row.id}.`,
      );
      state.reload();
    }
  }

  const columns = [
    {
      key: 'id',
      label: 'Entry #',
      render: (row) => <Link to={`/admin/history/${row.id}`}>#{row.id}</Link>,
    },
    { key: 'date', label: 'Date' },
    { key: 'type', label: 'Type' },
    { key: 'mess_name', label: 'Mess' },
    { key: 'item_name', label: 'Item' },
    {
      key: 'quantity',
      label: 'Quantity',
      align: 'right',
      render: (row) => `${formatQuantity(row.quantity)} ${row.unit_code}`,
    },
    {
      key: 'sender',
      label: 'Sender & note',
      render: (row) => (
        <div>
          <div>{row.created_by_name}</div>
          <div className="meta">{row.note || '—'}</div>
        </div>
      ),
    },
    {
      key: 'disputer',
      label: 'Disputed by & note',
      render: (row) => {
        const ev = disputeEvent(row);
        return ev ? (
          <div>
            <div>{ev.actor_name}</div>
            <div className="meta">{ev.note}</div>
          </div>
        ) : (
          '—'
        );
      },
    },
    {
      key: 'actions',
      label: 'Resolve',
      render: (row) => (
        <div className="actions">
          <button type="button" className="btn-secondary" onClick={() => openAction(row, 'cancel')}>
            {row.type === 'ISSUE' ? 'Cancel: the store was wrong' : 'Cancel: the mess was wrong'}
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => openAction(row, 'confirm')}
          >
            {row.type === 'ISSUE' ? 'Confirm: the mess was wrong' : 'Confirm: the store was wrong'}
          </button>
          {row.type === 'ISSUE' && (
            <button type="button" className="btn-danger" onClick={() => openAction(row, 'loss')}>
              Lost on the way
            </button>
          )}
        </div>
      ),
    },
  ];

  function dialogDescription() {
    if (!selected) return '';
    const { row, mode } = selected;
    if (mode === 'loss') {
      return (
        'Cancels the issue, accepts the received quantity for the mess, and records the missing ' +
        'difference as store wastage ("lost in transit").'
      );
    }
    if (row.type === 'ISSUE') {
      return mode === 'cancel'
        ? 'The full quantity goes back to the store.'
        : 'The full quantity goes to the mess.';
    }
    return mode === 'cancel'
      ? 'The full quantity goes back to the mess.'
      : 'The full quantity goes to the store.';
  }

  const pageErrors = collectPageErrors(action.errors, action.fieldErrors, [
    'note',
    'received_quantity',
  ]);

  return (
    <PageFrame title="Disputes">
      <Notice>{notice}</Notice>
      <DataTable
        columns={columns}
        rows={state.data?.results}
        loading={state.loading}
        error={state.error}
        onRetry={state.reload}
        emptyText="No open disputes."
      />
      <Pager page={page} count={state.data?.count || 0} onPage={setPage} />

      <ConfirmDialog
        open={selected !== null}
        title={
          selected ? `Resolve ${selected.row.type.toLowerCase()} #${selected.row.id}` : 'Resolve'
        }
        onClose={() => setSelected(null)}
      >
        {selected && (
          <form onSubmit={submit}>
            <p>
              <strong>{selected.row.item_name}</strong>: {formatQuantity(selected.row.quantity)}{' '}
              {selected.row.unit_code} ({selected.row.mess_name})
            </p>
            <p>{dialogDescription()}</p>

            {selected.mode === 'loss' && (
              <label>
                Received quantity ({selected.row.unit_code}; 0 if nothing arrived)
                <input
                  type="text"
                  inputMode="decimal"
                  required
                  value={receivedQty}
                  onChange={(e) => setReceivedQty(e.target.value)}
                />
                <FieldError
                  messages={qtyError ? [qtyError] : action.fieldErrors.received_quantity}
                />
              </label>
            )}

            <label>
              Resolution note
              <input
                type="text"
                maxLength={500}
                required
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <FieldError messages={action.fieldErrors.note} />
            </label>

            <ErrorList messages={pageErrors} />
            <button type="submit" disabled={action.busy}>
              Confirm resolution
            </button>
          </form>
        )}
      </ConfirmDialog>
    </PageFrame>
  );
}
