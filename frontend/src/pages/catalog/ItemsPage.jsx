import { useState } from 'react';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import DataTable from '../../components/DataTable.jsx';
import { ErrorList, FieldError, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { collectPageErrors } from '../../lib/errors.js';
import { formatQuantity } from '../../lib/quantity.js';

const EMPTY_FORM = {
  name: '',
  category: '',
  unit: '',
  reorder_level: '',
  is_active: true,
};

export default function ItemsPage() {
  const { user, api } = useAuth();
  const canEdit = user.role === 'ADMIN';
  const [categoryFilter, setCategoryFilter] = useState('');
  const [activeFilter, setActiveFilter] = useState('');

  const params = new URLSearchParams();
  if (categoryFilter) params.set('category', categoryFilter);
  if (activeFilter) params.set('is_active', activeFilter);
  const query = params.toString();

  const itemsState = useApiGet(`/api/items/${query ? `?${query}` : ''}`);
  const categoriesState = useApiGet('/api/categories/');
  const unitsState = useApiGet('/api/units/');
  const action = useAction();

  const [editing, setEditing] = useState(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [notice, setNotice] = useState('');

  const categories = categoriesState.data || [];
  const units = unitsState.data || [];

  function openCreate() {
    action.clear();
    setNotice('');
    setEditing(null);
    setForm({
      ...EMPTY_FORM,
      category: categories[0] ? String(categories[0].id) : '',
      unit: units[0] ? String(units[0].id) : '',
    });
    setDialogOpen(true);
  }

  function openEdit(item) {
    action.clear();
    setNotice('');
    setEditing(item);
    setForm({
      name: item.name,
      category: String(item.category),
      unit: String(item.unit),
      reorder_level: item.reorder_level === null ? '' : formatQuantity(item.reorder_level),
      is_active: item.is_active,
    });
    setDialogOpen(true);
  }

  async function save(event) {
    event.preventDefault();
    const reorderVal = form.reorder_level.trim() === '' ? null : form.reorder_level.trim();

    let payload;
    if (editing) {
      payload = {};
      if (form.name.trim() !== editing.name) payload.name = form.name.trim();
      if (Number(form.category) !== editing.category) payload.category = Number(form.category);
      if (Number(form.unit) !== editing.unit) payload.unit = Number(form.unit);
      const oldReorder =
        editing.reorder_level === null ? null : formatQuantity(editing.reorder_level);
      if (reorderVal !== oldReorder) payload.reorder_level = reorderVal;
      if (form.is_active !== editing.is_active) payload.is_active = form.is_active;

      if (Object.keys(payload).length === 0) {
        setDialogOpen(false);
        return;
      }
    } else {
      payload = {
        name: form.name.trim(),
        category: Number(form.category),
        unit: Number(form.unit),
        reorder_level: reorderVal,
        is_active: form.is_active,
      };
    }

    const ok = await action.run(() =>
      api(editing ? `/api/items/${editing.id}/` : '/api/items/', {
        method: editing ? 'PATCH' : 'POST',
        body: payload,
      }),
    );
    if (ok) {
      setDialogOpen(false);
      setNotice(editing ? 'Item updated.' : 'Item added.');
      itemsState.reload();
    }
  }

  const columns = [
    { key: 'name', label: 'Item' },
    { key: 'category_name', label: 'Category' },
    { key: 'unit_code', label: 'Unit' },
    {
      key: 'reorder_level',
      label: 'Reorder level',
      align: 'right',
      render: (row) => (row.reorder_level === null ? '—' : formatQuantity(row.reorder_level)),
    },
    {
      key: 'is_active',
      label: 'Status',
      render: (row) => (
        <StatusBadge
          status={row.is_active ? 'ACCEPTED' : 'CANCELLED'}
          text={row.is_active ? 'Active' : 'Inactive'}
        />
      ),
    },
    ...(canEdit
      ? [
          {
            key: 'actions',
            label: 'Action',
            render: (row) => (
              <button type="button" className="btn-secondary" onClick={() => openEdit(row)}>
                Edit
              </button>
            ),
          },
        ]
      : []),
  ];

  const pageErrors = collectPageErrors(action.errors, action.fieldErrors, [
    'name',
    'category',
    'unit',
    'reorder_level',
    'is_active',
  ]);

  return (
    <PageFrame title="Items">
      <Notice>{notice}</Notice>
      <div className="section-head">
        <div className="filters-bar">
          <label>
            Category
            <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)}>
              <option value="">All categories</option>
              {categories.map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {cat.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Status
            <select value={activeFilter} onChange={(e) => setActiveFilter(e.target.value)}>
              <option value="">All</option>
              <option value="true">Active only</option>
              <option value="false">Inactive only</option>
            </select>
          </label>
        </div>
        {canEdit ? (
          <button type="button" onClick={openCreate}>
            Add item
          </button>
        ) : (
          <p className="meta">Read-only list. Only the Admin can add or edit items.</p>
        )}
      </div>

      <DataTable
        columns={columns}
        rows={itemsState.data}
        loading={itemsState.loading}
        error={itemsState.error}
        onRetry={itemsState.reload}
        emptyText="No items match these filters."
      />

      <ConfirmDialog
        open={dialogOpen}
        title={editing ? 'Edit item' : 'Add item'}
        onClose={() => setDialogOpen(false)}
      >
        <form onSubmit={save}>
          <label>
            Name
            <input
              type="text"
              maxLength={150}
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
            <FieldError messages={action.fieldErrors.name} />
          </label>
          <label>
            Category
            <select
              required
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
            >
              <option value="">Choose a category</option>
              {categories.map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {cat.name}
                </option>
              ))}
            </select>
            <FieldError messages={action.fieldErrors.category} />
          </label>
          <label>
            Unit
            <select
              required
              value={form.unit}
              onChange={(e) => setForm({ ...form, unit: e.target.value })}
            >
              <option value="">Choose a unit</option>
              {units.map((unit) => (
                <option key={unit.id} value={unit.id}>
                  {unit.code} ({unit.name})
                </option>
              ))}
            </select>
            {editing && (
              <span className="meta">Unit cannot change after the first stock movement.</span>
            )}
            <FieldError messages={action.fieldErrors.unit} />
          </label>
          <label>
            Reorder level (optional)
            <input
              type="text"
              inputMode="decimal"
              value={form.reorder_level}
              onChange={(e) => setForm({ ...form, reorder_level: e.target.value })}
            />
            <FieldError messages={action.fieldErrors.reorder_level} />
          </label>
          <label>
            <input
              type="checkbox"
              checked={form.is_active}
              onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
            />
            Active
            <FieldError messages={action.fieldErrors.is_active} />
          </label>
          <ErrorList messages={pageErrors} />
          <div className="actions">
            <button type="submit" disabled={action.busy}>
              Save item
            </button>
          </div>
        </form>
      </ConfirmDialog>
    </PageFrame>
  );
}
