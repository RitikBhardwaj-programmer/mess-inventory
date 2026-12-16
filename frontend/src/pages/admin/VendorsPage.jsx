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

const EMPTY_VENDOR = { name: '', phone: '', is_active: true };

export default function VendorsPage() {
  const { api } = useAuth();
  const state = useApiGet('/api/vendors/');
  const action = useAction();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_VENDOR);
  const [notice, setNotice] = useState('');

  function openCreate() {
    action.clear();
    setNotice('');
    setEditing(null);
    setForm(EMPTY_VENDOR);
    setDialogOpen(true);
  }

  function openEdit(vendor) {
    action.clear();
    setNotice('');
    setEditing(vendor);
    setForm({ name: vendor.name, phone: vendor.phone || '', is_active: vendor.is_active });
    setDialogOpen(true);
  }

  async function save(event) {
    event.preventDefault();
    let payload;
    if (editing) {
      payload = {};
      if (form.name.trim() !== editing.name) payload.name = form.name.trim();
      if (form.phone.trim() !== (editing.phone || '')) payload.phone = form.phone.trim();
      if (form.is_active !== editing.is_active) payload.is_active = form.is_active;
      if (Object.keys(payload).length === 0) {
        setDialogOpen(false);
        return;
      }
    } else {
      payload = {
        name: form.name.trim(),
        phone: form.phone.trim(),
        is_active: form.is_active,
      };
    }

    const ok = await action.run(() =>
      api(editing ? `/api/vendors/${editing.id}/` : '/api/vendors/', {
        method: editing ? 'PATCH' : 'POST',
        body: payload,
      }),
    );
    if (ok) {
      setDialogOpen(false);
      setNotice(editing ? 'Vendor updated.' : 'Vendor added.');
      state.reload();
    }
  }

  const columns = [
    { key: 'name', label: 'Vendor name' },
    { key: 'phone', label: 'Phone', render: (row) => row.phone || '—' },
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
    {
      key: 'actions',
      label: 'Action',
      render: (row) => (
        <button type="button" className="btn-secondary" onClick={() => openEdit(row)}>
          Edit
        </button>
      ),
    },
  ];

  const pageErrors = collectPageErrors(action.errors, action.fieldErrors, [
    'name',
    'phone',
    'is_active',
  ]);

  return (
    <PageFrame title="Vendors">
      <Notice>{notice}</Notice>
      <div className="section-head">
        <p className="meta">Inactive vendors stay in receipt history and reports.</p>
        <button type="button" onClick={openCreate}>
          Add vendor
        </button>
      </div>

      <DataTable
        columns={columns}
        rows={state.data}
        loading={state.loading}
        error={state.error}
        onRetry={state.reload}
        emptyText="No vendors yet."
      />

      <ConfirmDialog
        open={dialogOpen}
        title={editing ? 'Edit vendor' : 'Add vendor'}
        onClose={() => setDialogOpen(false)}
      >
        <form onSubmit={save}>
          <label>
            Name
            <input
              type="text"
              maxLength={100}
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
            <FieldError messages={action.fieldErrors.name} />
          </label>
          <label>
            Phone (optional)
            <input
              type="text"
              maxLength={20}
              value={form.phone}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
            />
            <FieldError messages={action.fieldErrors.phone} />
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
          <button type="submit" disabled={action.busy}>
            Save vendor
          </button>
        </form>
      </ConfirmDialog>
    </PageFrame>
  );
}
