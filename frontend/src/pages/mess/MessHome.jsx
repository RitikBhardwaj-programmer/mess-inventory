import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import DataTable from '../../components/DataTable.jsx';
import { ErrorList, FieldError, LoadState, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import { today } from '../../lib/dates.js';
import { collectPageErrors, errorMessages } from '../../lib/errors.js';
import { formatQuantity } from '../../lib/quantity.js';

export default function MessHome() {
  const { user, api } = useAuth();
  const todayStr = today();

  const pendingState = useApiGet('/api/stock/movements/?type=ISSUE&status=PENDING', {
    allPages: true,
  });
  const todayConsumeState = useApiGet(
    `/api/stock/movements/?type=CONSUME&date_from=${todayStr}&date_to=${todayStr}`,
    { allPages: true },
  );
  const stockState = useApiGet(`/api/stock/balances/messes/${user.mess}/?in_stock=true`);

  const acceptAction = useAction();
  const disputeAction = useAction();

  const [disputing, setDisputing] = useState(null);
  const [disputeNote, setDisputeNote] = useState('');
  const [notice, setNotice] = useState('');
  const [batchResults, setBatchResults] = useState([]);

  const pending = pendingState.data?.results || [];
  const todayConsumeCount = (todayConsumeState.data?.results || []).filter(
    (m) => !m.reversed_by,
  ).length;

  async function acceptOne(row) {
    setNotice('');
    setBatchResults([]);
    const ok = await acceptAction.run(() =>
      api(`/api/stock/issues/${row.id}/accept/`, { method: 'POST', body: {} }),
    );
    if (ok) {
      setNotice(`Accepted issue #${row.id} (${row.item_name}).`);
      pendingState.reload();
      stockState.reload();
    }
  }

  async function acceptAll() {
    setNotice('');
    const results = [];
    await acceptAction.run(async () => {
      for (const row of pending) {
        try {
          await api(`/api/stock/issues/${row.id}/accept/`, { method: 'POST', body: {} });
          results.push(`#${row.id} (${row.item_name}): Accepted`);
        } catch (err) {
          results.push(`#${row.id} (${row.item_name}): ${errorMessages(err).join(' ')}`);
        }
      }
    });
    setBatchResults(results);
    pendingState.reload();
    stockState.reload();
  }

  function openDispute(row) {
    disputeAction.clear();
    setNotice('');
    setDisputing(row);
    setDisputeNote('');
  }

  async function submitDispute(event) {
    event.preventDefault();
    const target = disputing;
    const ok = await disputeAction.run(() =>
      api(`/api/stock/issues/${target.id}/dispute/`, {
        method: 'POST',
        body: { note: disputeNote.trim() },
      }),
    );
    if (ok) {
      setDisputing(null);
      setNotice(`Disputed issue #${target.id}. The Admin will decide.`);
      pendingState.reload();
    }
  }

  const issueCols = [
    {
      key: 'id',
      label: 'Entry #',
      render: (row) => <Link to={`/mess/history/${row.id}`}>#{row.id}</Link>,
    },
    { key: 'date', label: 'Date' },
    { key: 'item_name', label: 'Item' },
    {
      key: 'quantity',
      label: 'Quantity',
      align: 'right',
      render: (row) => `${formatQuantity(row.quantity)} ${row.unit_code}`,
    },
    { key: 'note', label: 'Note', render: (row) => row.note || '—' },
    {
      key: 'actions',
      label: 'Action',
      render: (row) => (
        <div className="actions">
          <button type="button" disabled={acceptAction.busy} onClick={() => acceptOne(row)}>
            Accept
          </button>
          <button
            type="button"
            className="btn-secondary"
            disabled={acceptAction.busy}
            onClick={() => openDispute(row)}
          >
            Dispute
          </button>
        </div>
      ),
    },
  ];

  const stockCols = [
    { key: 'item_name', label: 'Item' },
    { key: 'category_name', label: 'Category' },
    {
      key: 'balance',
      label: 'In stock now',
      align: 'right',
      render: (row) => `${formatQuantity(row.balance)} ${row.unit_code}`,
    },
  ];

  return (
    <PageFrame title="Mess home">
      {user.mess_name && (
        <p>
          <strong>{user.mess_name}</strong>
        </p>
      )}

      {!todayConsumeState.loading && !todayConsumeState.error && (
        <div role="status">
          {todayConsumeCount === 0 ? (
            <>
              Today&apos;s consumption is not entered yet.{' '}
              <Link to="/mess/consumption">Enter today&apos;s consumption</Link>
            </>
          ) : (
            <>
              Today&apos;s consumption is entered ({todayConsumeCount} item(s)).{' '}
              <Link to="/mess/consumption">View or edit today&apos;s date</Link>
            </>
          )}
        </div>
      )}

      <Notice>{notice}</Notice>
      <ErrorList messages={collectPageErrors(acceptAction.errors, acceptAction.fieldErrors)} />
      {batchResults.length > 0 && (
        <ul role="status">
          {batchResults.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      )}

      <div className="section-head">
        <h2>Pending issues from store</h2>
        {pending.length > 1 && (
          <button type="button" disabled={acceptAction.busy} onClick={acceptAll}>
            Accept all ({pending.length})
          </button>
        )}
      </div>
      <DataTable
        columns={issueCols}
        rows={pending}
        loading={pendingState.loading}
        error={pendingState.error}
        onRetry={pendingState.reload}
        emptyText="No pending issues."
      />

      <div className="section-head">
        <h2>Current stock</h2>
        <div className="actions">
          <Link className="btn" to="/mess/consumption">
            Daily consumption
          </Link>
          <Link className="btn btn-secondary" to="/mess/returns/new">
            Return stock
          </Link>
        </div>
      </div>

      <LoadState
        loading={stockState.loading && !stockState.data}
        error={stockState.error}
        onRetry={stockState.reload}
        empty={!stockState.loading && (!stockState.data || stockState.data.length === 0)}
        emptyText="No items in stock."
      >
        <DataTable columns={stockCols} rows={stockState.data} rowKey={(row) => row.item} />
      </LoadState>

      <ConfirmDialog
        open={disputing !== null}
        title={disputing ? `Dispute issue #${disputing.id}` : 'Dispute issue'}
        onClose={() => setDisputing(null)}
      >
        {disputing && (
          <form onSubmit={submitDispute}>
            <p>
              Store issued {formatQuantity(disputing.quantity)} {disputing.unit_code} of{' '}
              {disputing.item_name}.
            </p>
            <p className="meta">The Admin will check with both sides and decide.</p>
            <label>
              Reason for dispute
              <input
                type="text"
                maxLength={500}
                required
                placeholder="For example: received 80 kg, not 100 kg"
                value={disputeNote}
                onChange={(e) => setDisputeNote(e.target.value)}
              />
              <FieldError messages={disputeAction.fieldErrors.note} />
            </label>
            <ErrorList
              messages={collectPageErrors(disputeAction.errors, disputeAction.fieldErrors, [
                'note',
              ])}
            />
            <button type="submit" className="btn-danger" disabled={disputeAction.busy}>
              Dispute issue
            </button>
          </form>
        )}
      </ConfirmDialog>
    </PageFrame>
  );
}
