import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import DataTable from '../../components/DataTable.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { compareQuantity, formatQuantity } from '../../lib/quantity.js';

export default function StockBalancesPage() {
  const { user } = useAuth();
  const isStore = user.role === 'STORE_MANAGER';
  const [category, setCategory] = useState('');
  const [inStockOnly, setInStockOnly] = useState(false);

  const params = new URLSearchParams();
  if (category) params.set('category', category);
  if (inStockOnly) params.set('in_stock', 'true');
  const query = params.toString();

  const balanceUrl = isStore
    ? `/api/stock/balances/store/${query ? `?${query}` : ''}`
    : `/api/stock/balances/messes/${user.mess}/${query ? `?${query}` : ''}`;

  const balancesState = useApiGet(balanceUrl);
  const categoriesState = useApiGet('/api/categories/');
  const itemsState = useApiGet(isStore ? '/api/items/' : null);

  const reorderByItem = new Map((itemsState.data || []).map((i) => [i.id, i.reorder_level]));

  const columns = [
    { key: 'item_name', label: 'Item' },
    { key: 'category_name', label: 'Category' },
    {
      key: 'balance',
      label: 'In stock now',
      align: 'right',
      render: (row) => `${formatQuantity(row.balance)} ${row.unit_code}`,
    },
    ...(isStore
      ? [
          {
            key: 'status',
            label: 'Stock status',
            render: (row) => {
              const reorder = reorderByItem.get(row.item);
              const isLow =
                row.is_active &&
                reorder !== null &&
                reorder !== undefined &&
                compareQuantity(row.balance, reorder) <= 0;
              return isLow ? (
                <StatusBadge
                  status="DISPUTED"
                  text={`Low (reorder ≤ ${formatQuantity(reorder)})`}
                />
              ) : (
                <StatusBadge status="ACCEPTED" text="OK" />
              );
            },
          },
        ]
      : []),
  ];

  return (
    <PageFrame title={isStore ? 'Store stock' : `${user.mess_name || 'Mess'} stock`}>
      <div className="section-head">
        <div className="filters-bar">
          <label>
            Category
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">All categories</option>
              {(categoriesState.data || []).map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {cat.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            <input
              type="checkbox"
              checked={inStockOnly}
              onChange={(e) => setInStockOnly(e.target.checked)}
            />
            In stock only
          </label>
        </div>
        {!isStore && (
          <Link to="/mess/consumption">
            <button type="button">Enter consumption</button>
          </Link>
        )}
      </div>

      <DataTable
        columns={columns}
        rows={balancesState.data}
        rowKey={(row) => row.item}
        loading={balancesState.loading}
        error={balancesState.error}
        onRetry={balancesState.reload}
        emptyText="No items in stock."
      />
    </PageFrame>
  );
}
