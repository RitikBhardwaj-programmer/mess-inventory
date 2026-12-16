import { Link } from 'react-router-dom';
import { useApiGet } from '../../api/useApiGet.js';
import DataTable from '../../components/DataTable.jsx';
import { LoadState } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { formatQuantity } from '../../lib/quantity.js';

export default function AdminHome() {
  const state = useApiGet('/api/reports/dashboard/');
  const data = state.data && !Array.isArray(state.data) ? state.data : null;

  const lowItems = (data?.store_stock || []).filter((item) => item.is_low);

  const lowCols = [
    { key: 'item_name', label: 'Item' },
    {
      key: 'balance',
      label: 'In stock now',
      align: 'right',
      render: (row) => `${formatQuantity(row.balance)} ${row.unit_code}`,
    },
    {
      key: 'reorder_level',
      label: 'Reorder level',
      align: 'right',
      render: (row) => `${formatQuantity(row.reorder_level)} ${row.unit_code}`,
    },
  ];

  const queueCols = [
    {
      key: 'id',
      label: 'Entry #',
      render: (row) => <Link to={`/admin/history/${row.id}`}>#{row.id}</Link>,
    },
    { key: 'date', label: 'Date' },
    { key: 'type', label: 'Type' },
    { key: 'mess_name', label: 'Mess', render: (row) => row.mess_name || 'Store' },
    { key: 'item_name', label: 'Item' },
    {
      key: 'quantity',
      label: 'Quantity',
      align: 'right',
      render: (row) => `${formatQuantity(row.quantity)} ${row.unit_code}`,
    },
    {
      key: 'status',
      label: 'Status',
      render: (row) => <StatusBadge status={row.status} />,
    },
  ];

  const stockCols = [
    { key: 'item_name', label: 'Item' },
    {
      key: 'balance',
      label: 'In stock now',
      align: 'right',
      render: (row) => `${formatQuantity(row.balance)} ${row.unit_code}`,
    },
    {
      key: 'reorder_level',
      label: 'Reorder level',
      align: 'right',
      render: (row) =>
        row.reorder_level === null ? '—' : `${formatQuantity(row.reorder_level)} ${row.unit_code}`,
    },
    {
      key: 'is_low',
      label: 'Status',
      render: (row) =>
        row.is_low ? (
          <StatusBadge status="DISPUTED" text="Low" />
        ) : (
          <StatusBadge status="ACCEPTED" text="OK" />
        ),
    },
  ];

  return (
    <PageFrame title="Admin dashboard">
      <LoadState
        loading={state.loading && !data}
        error={state.error}
        onRetry={state.reload}
        empty={!data}
      >
        {data && (
          <>
            <div className="card-grid">
              <div className="stat-card">
                <div className="meta">Low stock items</div>
                <div className="stat-value">{data.low_stock_count}</div>
                <Link to="/admin/items">View items</Link>
              </div>
              <div className="stat-card">
                <div className="meta">Open disputes</div>
                <div className="stat-value">{data.disputed.count}</div>
                <Link to="/admin/disputes">Resolve disputes</Link>
              </div>
              <div className="stat-card">
                <div className="meta">Pending issues</div>
                <div className="stat-value">{data.pending_issues.count}</div>
                <Link to="/admin/history">View history</Link>
              </div>
              <div className="stat-card">
                <div className="meta">Pending returns</div>
                <div className="stat-value">{data.pending_returns.count}</div>
                <Link to="/admin/history">View history</Link>
              </div>
              <div className="stat-card">
                <div className="meta">No consumption yesterday</div>
                <div className="stat-value">{data.messes_without_consumption_yesterday.length}</div>
                <Link to="/admin/reports/consumption">Consumption report</Link>
              </div>
            </div>

            <div className="section-head">
              <h2>Low stock</h2>
              <Link to="/admin/entries/new">Record receipt</Link>
            </div>
            <DataTable
              columns={lowCols}
              rows={lowItems}
              rowKey={(row) => row.item}
              emptyText="No items below reorder level."
            />

            <div className="section-head">
              <h2>Disputed issues and returns ({data.disputed.count})</h2>
              <Link to="/admin/disputes">Resolve disputes</Link>
            </div>
            <DataTable
              columns={queueCols}
              rows={data.disputed.oldest}
              emptyText="No open disputes."
            />

            <div className="section-head">
              <h2>Pending issues ({data.pending_issues.count})</h2>
              <Link to="/admin/history">All movements</Link>
            </div>
            <DataTable
              columns={queueCols}
              rows={data.pending_issues.oldest}
              emptyText="No pending issues."
            />

            <div className="section-head">
              <h2>Pending returns ({data.pending_returns.count})</h2>
              <Link to="/admin/history">All movements</Link>
            </div>
            <DataTable
              columns={queueCols}
              rows={data.pending_returns.oldest}
              emptyText="No pending returns."
            />

            <div className="section-head">
              <h2>Messes without consumption yesterday</h2>
              <Link to="/admin/reports/consumption">Consumption report</Link>
            </div>
            {data.messes_without_consumption_yesterday.length === 0 ? (
              <p className="meta">Every active mess entered consumption yesterday.</p>
            ) : (
              <ul>
                {data.messes_without_consumption_yesterday.map((m) => (
                  <li key={m.id}>{m.name}</li>
                ))}
              </ul>
            )}

            <div className="section-head">
              <h2>Store stock</h2>
              <Link to="/admin/reports/issues">Open reports</Link>
            </div>
            <DataTable
              columns={stockCols}
              rows={data.store_stock}
              rowKey={(row) => row.item}
              emptyText="No items in store."
            />
          </>
        )}
      </LoadState>
    </PageFrame>
  );
}
