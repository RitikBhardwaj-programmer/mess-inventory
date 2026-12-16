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
import StatusBadge from '../../components/StatusBadge.jsx';
import { collectPageErrors } from '../../lib/errors.js';
import { formatQuantity } from '../../lib/quantity.js';

export default function StoreReturnsPage() {
  const { api } = useAuth();
  const [statusFilter, setStatusFilter] = useState('PENDING');
  const [page, setPage] = useState(1);

  const params = new URLSearchParams({ type: 'RETURN', page: String(page) });
  if (statusFilter) params.set('status', statusFilter);

  const returnsState = useApiGet(`/api/stock/movements/?${params.toString()}`);
  const rowAction = useAction();
  const disputeAction = useAction();

  const [disputing, setDisputing] = useState(null);
  const [disputeNote, setDisputeNote] = useState('');
  const [notice, setNotice] = useState('');

  async function acceptReturn(row) {
    setNotice('');
    const ok = await rowAction.run(() =>
      api(`/api/stock/returns/${row.id}/accept/`, { method: 'POST', body: {} }),
    );
    if (ok) {
      setNotice(`Accepted return #${row.id} (${row.item_name}).`);
      returnsState.reload();
    }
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
      api(`/api/stock/returns/${target.id}/dispute/`, {
        method: 'POST',
        body: { note: disputeNote.trim() },
      }),
    );
    if (ok) {
      setDisputing(null);
      setNotice(`Disputed return #${target.id}. Admin will decide.`);
      returnsState.reload();
    }
  }

  const columns = [
    {
      key: 'id',
      label: 'Entry #',
      render: (row) => <Link to={`/store/history/${row.id}`}>#{row.id}</Link>,
    },
    { key: 'date', label: 'Date' },
    { key: 'mess_name', label: 'From mess' },
    { key: 'item_name', label: 'Item' },
    {
      key: 'quantity',
      label: 'Quantity',
      align: 'right',
      render: (row) => `${formatQuantity(row.quantity)} ${row.unit_code}`,
    },
    { key: 'note', label: 'Note', render: (row) => row.note || '—' },
    {
      key: 'status',
      label: 'Status',
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: 'actions',
      label: 'Action',
      render: (row) =>
        row.status === 'PENDING' ? (
          <div className="actions">
            <button type="button" disabled={rowAction.busy} onClick={() => acceptReturn(row)}>
              Accept
            </button>
            <button
              type="button"
              className="btn-secondary"
              disabled={rowAction.busy}
              onClick={() => openDispute(row)}
            >
              Dispute
            </button>
          </div>
        ) : (
          '—'
        ),
    },
  ];

  return (
    <PageFrame title="Returns from messes">
      <Notice>{notice}</Notice>
      <ErrorList messages={collectPageErrors(rowAction.errors, rowAction.fieldErrors)} />

      <div className="filters-bar">
        <label>
          Status
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="PENDING">Pending only</option>
            <option value="">All statuses</option>
            <option value="DISPUTED">Disputed</option>
            <option value="ACCEPTED">Accepted</option>
            <option value="CANCELLED">Cancelled</option>
          </select>
        </label>
      </div>

      <DataTable
        columns={columns}
        rows={returnsState.data?.results}
        loading={returnsState.loading}
        error={returnsState.error}
        onRetry={returnsState.reload}
        emptyText="No returns match this filter."
      />
      <Pager page={page} count={returnsState.data?.count || 0} onPage={setPage} />

      <ConfirmDialog
        open={disputing !== null}
        title={disputing ? `Dispute return #${disputing.id}` : 'Dispute return'}
        onClose={() => setDisputing(null)}
      >
        {disputing && (
          <form onSubmit={submitDispute}>
            <p>
              {disputing.mess_name} returned {formatQuantity(disputing.quantity)}{' '}
              {disputing.unit_code} of {disputing.item_name}.
            </p>
            <p className="meta">The Admin will check with both sides and decide.</p>
            <label>
              Reason for dispute
              <input
                type="text"
                maxLength={500}
                required
                placeholder="For example: received 8 kg, not 10 kg"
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
              Dispute return
            </button>
          </form>
        )}
      </ConfirmDialog>
    </PageFrame>
  );
}
