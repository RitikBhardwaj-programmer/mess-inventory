import { useState } from 'react';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import DataTable from '../../components/DataTable.jsx';
import { ErrorList, FieldError, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import { collectPageErrors } from '../../lib/errors.js';

export default function CategoriesPage() {
  const { api } = useAuth();
  const state = useApiGet('/api/categories/');
  const action = useAction();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [name, setName] = useState('');
  const [notice, setNotice] = useState('');

  function openCreate() {
    action.clear();
    setNotice('');
    setEditing(null);
    setName('');
    setDialogOpen(true);
  }

  function openEdit(cat) {
    action.clear();
    setNotice('');
    setEditing(cat);
    setName(cat.name);
    setDialogOpen(true);
  }

  async function save(event) {
    event.preventDefault();
    const cleaned = name.trim();
    if (editing && cleaned === editing.name) {
      setDialogOpen(false);
      return;
    }
    const ok = await action.run(() =>
      api(editing ? `/api/categories/${editing.id}/` : '/api/categories/', {
        method: editing ? 'PATCH' : 'POST',
        body: { name: cleaned },
      }),
    );
    if (ok) {
      setDialogOpen(false);
      setNotice(editing ? 'Category renamed.' : 'Category added.');
      state.reload();
    }
  }

  const columns = [
    { key: 'name', label: 'Category' },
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

  const pageErrors = collectPageErrors(action.errors, action.fieldErrors, ['name']);

  return (
    <PageFrame title="Categories">
      <Notice>{notice}</Notice>
      <div className="section-head">
        <p className="meta">Items are grouped into these categories.</p>
        <button type="button" onClick={openCreate}>
          Add category
        </button>
      </div>

      <DataTable
        columns={columns}
        rows={state.data}
        loading={state.loading}
        error={state.error}
        onRetry={state.reload}
        emptyText="No categories yet."
      />

      <ConfirmDialog
        open={dialogOpen}
        title={editing ? 'Rename category' : 'Add category'}
        onClose={() => setDialogOpen(false)}
      >
        <form onSubmit={save}>
          <label>
            Name
            <input
              type="text"
              maxLength={100}
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <FieldError messages={action.fieldErrors.name} />
          </label>
          <ErrorList messages={pageErrors} />
          <button type="submit" disabled={action.busy}>
            Save category
          </button>
        </form>
      </ConfirmDialog>
    </PageFrame>
  );
}
