import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import DataTable from '../../components/DataTable.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import Pager from '../../components/Pager.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { formatQuantity } from '../../lib/quantity.js';

const TYPES = [
  ['RECEIPT', 'Receipt'],
  ['ISSUE', 'Issue'],
  ['RETURN', 'Return'],
  ['CONSUME', 'Consumption'],
  ['WASTE', 'Wastage'],
  ['ADJUST', 'Adjustment'],
  ['REVERSAL', 'Reversal'],
];

const STATUSES = [
  ['PENDING', 'Pending'],
  ['ACCEPTED', 'Accepted'],
  ['DISPUTED', 'Disputed'],
  ['CANCELLED', 'Cancelled'],
];

const BASE_PATH = {
  ADMIN: '/admin/history',
  STORE_MANAGER: '/store/history',
  MESS_MANAGER: '/mess/history',
};

export default function HistoryPage() {
  const { user } = useAuth();
  const [filters, setFilters] = useState({
    type: '',
    status: '',
    item: '',
    category: '',
    mess: '',
    vendor: '',
    date_from: '',
    date_to: '',
  });
  const [page, setPage] = useState(1);

  const params = new URLSearchParams();
  params.set('page', String(page));
  Object.entries(filters).forEach(([k, v]) => {
    if (v) params.set(k, v);
  });

  const movementsState = useApiGet(`/api/stock/movements/?${params.toString()}`);
  const itemsState = useApiGet('/api/items/');
  const categoriesState = useApiGet('/api/categories/');
  const messesState = useApiGet(user.role !== 'MESS_MANAGER' ? '/api/messes/' : null);
  const vendorsState = useApiGet(user.role !== 'MESS_MANAGER' ? '/api/vendors/' : null);

  function updateFilter(key, val) {
    setFilters((old) => ({ ...old, [key]: val }));
    setPage(1);
  }

  const basePath = BASE_PATH[user.role];

  const columns = [
    {
      key: 'id',
      label: 'Entry #',
      render: (row) => <Link to={`${basePath}/${row.id}`}>#{row.id}</Link>,
    },
    { key: 'date', label: 'Date' },
    { key: 'type', label: 'Type' },
    { key: 'item_name', label: 'Item' },
    {
      key: 'quantity',
      label: 'Quantity',
      align: 'right',
      render: (row) => `${formatQuantity(row.quantity)} ${row.unit_code}`,
    },
    {
      key: 'place',
      label: 'Location / Side',
      render: (row) => row.mess_name || row.vendor_name || 'Store',
    },
    {
      key: 'status',
      label: 'Status',
      render: (row) =>
        row.reversed_by ? (
          <StatusBadge status="CANCELLED" text={`Reversed by #${row.reversed_by}`} />
        ) : (
          <StatusBadge status={row.status} />
        ),
    },
    { key: 'created_by_name', label: 'By' },
  ];

  return (
    <PageFrame title="History">
      <div className="filters-bar">
        <label>
          Type
          <select value={filters.type} onChange={(e) => updateFilter('type', e.target.value)}>
            <option value="">All types</option>
            {TYPES.map(([val, label]) => (
              <option key={val} value={val}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Status
          <select value={filters.status} onChange={(e) => updateFilter('status', e.target.value)}>
            <option value="">All statuses</option>
            {STATUSES.map(([val, label]) => (
              <option key={val} value={val}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Item
          <select value={filters.item} onChange={(e) => updateFilter('item', e.target.value)}>
            <option value="">All items</option>
            {(itemsState.data || []).map((i) => (
              <option key={i.id} value={i.id}>
                {i.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Category
          <select
            value={filters.category}
            onChange={(e) => updateFilter('category', e.target.value)}
          >
            <option value="">All categories</option>
            {(categoriesState.data || []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        {user.role !== 'MESS_MANAGER' && (
          <>
            <label>
              Mess
              <select value={filters.mess} onChange={(e) => updateFilter('mess', e.target.value)}>
                <option value="">All messes</option>
                {(messesState.data || []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Vendor
              <select
                value={filters.vendor}
                onChange={(e) => updateFilter('vendor', e.target.value)}
              >
                <option value="">All vendors</option>
                {(vendorsState.data || []).map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
        <label>
          From
          <input
            type="date"
            value={filters.date_from}
            onChange={(e) => updateFilter('date_from', e.target.value)}
          />
        </label>
        <label>
          To
          <input
            type="date"
            value={filters.date_to}
            onChange={(e) => updateFilter('date_to', e.target.value)}
          />
        </label>
      </div>

      <DataTable
        columns={columns}
        rows={movementsState.data?.results}
        loading={movementsState.loading}
        error={movementsState.error}
        onRetry={movementsState.reload}
        emptyText="No movements match these filters."
      />
      <Pager page={page} count={movementsState.data?.count || 0} onPage={setPage} />
    </PageFrame>
  );
}
