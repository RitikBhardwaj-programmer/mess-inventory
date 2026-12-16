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

const EMPTY_MESS = { name: '', hostel_name: '', is_active: true };

export default function MessesPage() {
  const { api } = useAuth();
  const state = useApiGet('/api/messes/');
  const action = useAction();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_MESS);
  const [notice, setNotice] = useState('');

  function openCreate() {
    action.clear();
    setNotice('');
    setEditing(null);
    setForm(EMPTY_MESS);
    setDialogOpen(true);
  }

  function openEdit(mess) {
    action.clear();
    setNotice('');
    setEditing(mess);
    setForm({ name: mess.name, hostel_name: mess.hostel_name, is_active: mess.is_active });
    setDialogOpen(true);
  }

  async function save(event) {
    event.preventDefault();
    let payload;
    if (editing) {
      payload = {};
      if (form.name.trim() !== editing.name) payload.name = form.name.trim();
      if (form.hostel_name.trim() !== editing.hostel_name) {
        payload.hostel_name = form.hostel_name.trim();
      }
      if (form.is_active !== editing.is_active) payload.is_active = form.is_active;
      if (Object.keys(payload).length === 0) {
        setDialogOpen(false);
        return;
      }
    } else {
      payload = {
        name: form.name.trim(),
        hostel_name: form.hostel_name.trim(),
        is_active: form.is_active,
      };
    }

    const ok = await action.run(() =>
      api(editing ? `/api/messes/${editing.id}/` : '/api/messes/', {
        method: editing ? 'PATCH' : 'POST',
        body: payload,
      }),
    );
    if (ok) {
      setDialogOpen(false);
      setNotice(editing ? 'Mess updated.' : 'Mess added.');
      state.reload();
    }
  }

  const columns = [
    { key: 'name', label: 'Mess name' },
    { key: 'hostel_name', label: 'Hostel' },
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
    'hostel_name',
    'is_active',
  ]);

  return (
    <PageFrame title="Messes">
      <Notice>{notice}</Notice>
      <div className="section-head">
        <p className="meta">
          Messes stay in history and reports when switched off. Deactivate a mess&apos;s manager
          before switching off the mess.
        </p>
        <button type="button" onClick={openCreate}>
          Add mess
        </button>
      </div>

      <DataTable
        columns={columns}
        rows={state.data}
        loading={state.loading}
        error={state.error}
        onRetry={state.reload}
        emptyText="No messes yet."
      />

      <ConfirmDialog
        open={dialogOpen}
        title={editing ? 'Edit mess' : 'Add mess'}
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
            Hostel name
            <input
              type="text"
              maxLength={100}
              required
              value={form.hostel_name}
              onChange={(e) => setForm({ ...form, hostel_name: e.target.value })}
            />
            <FieldError messages={action.fieldErrors.hostel_name} />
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
            Save mess
          </button>
        </form>
      </ConfirmDialog>
    </PageFrame>
  );
}
