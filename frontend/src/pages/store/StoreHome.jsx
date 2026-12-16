import { Link } from 'react-router-dom';
import { useApiGet } from '../../api/useApiGet.js';
import DataTable from '../../components/DataTable.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { compareQuantity, formatQuantity } from '../../lib/quantity.js';

export default function StoreHome() {
  const returnsState = useApiGet('/api/stock/movements/?type=RETURN&status=PENDING');
  const balancesState = useApiGet('/api/stock/balances/store/');
  const itemsState = useApiGet('/api/items/');

  const reorderByItem = new Map(
    (itemsState.data || []).map((item) => [item.id, item.reorder_level]),
  );

  const lowStockRows = (balancesState.data || [])
    .map((row) => {
      const reorder = reorderByItem.get(row.item);
      if (!row.is_active || reorder === null || reorder === undefined) return null;
      if (compareQuantity(row.balance, reorder) > 0) return null;
      return { ...row, reorder_level: reorder };
    })
    .filter(Boolean);

  const pendingReturns = returnsState.data?.results || [];

  const returnCols = [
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
    {
      key: 'status',
      label: 'Status',
      render: (row) => <StatusBadge status={row.status} />,
    },
  ];

  const lowCols = [
    { key: 'item_name', label: 'Item' },
    { key: 'category_name', label: 'Category' },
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

  return (
    <PageFrame title="Store home">
      <div className="actions" style={{ marginBottom: '20px' }}>
        <Link to="/store/receipts/new">
          <button type="button">Record receipt</button>
        </Link>
        <Link to="/store/issues/new">
          <button type="button">Issue to a mess</button>
        </Link>
        <Link to="/store/returns">
          <button type="button" className="btn-secondary">
            Pending returns ({returnsState.data?.count ?? 0})
          </button>
        </Link>
        <Link to="/store/stock">
          <button type="button" className="btn-secondary">
            View store stock
          </button>
        </Link>
      </div>

      <div className="section-head">
        <h2>Returns waiting for acceptance</h2>
        <Link to="/store/returns">Manage returns</Link>
      </div>
      <DataTable
        columns={returnCols}
        rows={pendingReturns}
        loading={returnsState.loading}
        error={returnsState.error}
        onRetry={returnsState.reload}
        emptyText="No pending returns."
      />

      <div className="section-head">
        <h2>Low stock items</h2>
        <Link to="/store/receipts/new">Record receipt</Link>
      </div>
      <DataTable
        columns={lowCols}
        rows={lowStockRows}
        rowKey={(row) => row.item}
        loading={balancesState.loading || itemsState.loading}
        error={balancesState.error || itemsState.error}
        onRetry={() => {
          balancesState.reload();
          itemsState.reload();
        }}
        emptyText="No items below reorder level."
      />
    </PageFrame>
  );
}
