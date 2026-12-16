import { useState } from 'react';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import DataTable from '../../components/DataTable.jsx';
import { ErrorList, FieldError, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import { collectPageErrors } from '../../lib/errors.js';

const EMPTY_UNIT = { code: '', name: '', allows_decimal: true };

export default function UnitsPage() {
  const { user, api } = useAuth();
  const canEdit = user.role === 'STORE_MANAGER';
  const state = useApiGet('/api/units/');
  const action = useAction();
  const removeAction = useAction();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_UNIT);
  const [confirmDelete, setConfirmDelete] = useState(null);
  const [notice, setNotice] = useState('');

  function openCreate() {
    action.clear();
    setNotice('');
    setEditing(null);
    setForm(EMPTY_UNIT);
    setDialogOpen(true);
  }

  function openEdit(unit) {
    action.clear();
    setNotice('');
    setEditing(unit);
    setForm({ code: unit.code, name: unit.name, allows_decimal: unit.allows_decimal });
    setDialogOpen(true);
  }

  async function save(event) {
    event.preventDefault();
    let payload;
    if (editing) {
      payload = {};
      if (form.code.trim() !== editing.code) payload.code = form.code.trim();
      if (form.name.trim() !== editing.name) payload.name = form.name.trim();
      if (form.allows_decimal !== editing.allows_decimal) {
        payload.allows_decimal = form.allows_decimal;
      }
      if (Object.keys(payload).length === 0) {
        setDialogOpen(false);
        return;
      }
    } else {
      payload = {
        code: form.code.trim(),
        name: form.name.trim(),
        allows_decimal: form.allows_decimal,
      };
    }

    const ok = await action.run(() =>
      api(editing ? `/api/units/${editing.id}/` : '/api/units/', {
        method: editing ? 'PATCH' : 'POST',
        body: payload,
      }),
    );
    if (ok) {
      setDialogOpen(false);
      setNotice(editing ? 'Unit updated.' : 'Unit added.');
      state.reload();
    }
  }

  async function deleteUnit() {
    const target = confirmDelete;
    const ok = await removeAction.run(() => api(`/api/units/${target.id}/`, { method: 'DELETE' }));
    if (ok) {
      setConfirmDelete(null);
      setNotice(`Deleted unit ${target.code}.`);
      state.reload();
    }
  }

  const columns = [
    { key: 'code', label: 'Code' },
    { key: 'name', label: 'Name' },
    {
      key: 'allows_decimal',
      label: 'Decimals',
      render: (row) => (row.allows_decimal ? 'Yes (e.g. 1.5)' : 'Whole numbers only'),
    },
    ...(canEdit
      ? [
          {
            key: 'actions',
            label: 'Action',
            render: (row) => (
              <div className="actions">
                <button type="button" className="btn-secondary" onClick={() => openEdit(row)}>
                  Edit
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => {
                    removeAction.clear();
                    setNotice('');
                    setConfirmDelete(row);
                  }}
                >
                  Delete
                </button>
              </div>
            ),
          },
        ]
      : []),
  ];

  const pageErrors = collectPageErrors(action.errors, action.fieldErrors, [
    'code',
    'name',
    'allows_decimal',
  ]);

  return (
    <PageFrame title="Units">
      <Notice>{notice}</Notice>
      <div className="section-head">
        <p className="meta">
          {canEdit
            ? 'Add or edit measurement units. An unused unit can be deleted.'
            : 'Read-only list. Only the Store Manager can add or edit units.'}
        </p>
        {canEdit && (
          <button type="button" onClick={openCreate}>
            Add unit
          </button>
        )}
      </div>

      <DataTable
        columns={columns}
        rows={state.data}
        loading={state.loading}
        error={state.error}
        onRetry={state.reload}
        emptyText="No units yet."
      />

      <ConfirmDialog
        open={dialogOpen}
        title={editing ? 'Edit unit' : 'Add unit'}
        onClose={() => setDialogOpen(false)}
      >
        <form onSubmit={save}>
          <label>
            Code (short, e.g. kg)
            <input
              type="text"
              maxLength={50}
              required
              value={form.code}
              onChange={(e) => setForm({ ...form, code: e.target.value })}
            />
            <FieldError messages={action.fieldErrors.code} />
          </label>
          <label>
            Name (e.g. Kilogram)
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
            <input
              type="checkbox"
              checked={form.allows_decimal}
              onChange={(e) => setForm({ ...form, allows_decimal: e.target.checked })}
            />
            Allow decimal quantities
            <FieldError messages={action.fieldErrors.allows_decimal} />
          </label>
          <ErrorList messages={pageErrors} />
          <button type="submit" disabled={action.busy}>
            Save unit
          </button>
        </form>
      </ConfirmDialog>

      <ConfirmDialog
        open={confirmDelete !== null}
        title="Delete unit"
        onClose={() => setConfirmDelete(null)}
      >
        {confirmDelete && (
          <>
            <p>
              Delete unit <strong>{confirmDelete.code}</strong> ({confirmDelete.name})? This works
              only if no item uses it.
            </p>
            <ErrorList
              messages={collectPageErrors(removeAction.errors, removeAction.fieldErrors)}
            />
            <div className="actions">
              <button
                type="button"
                className="btn-danger"
                disabled={removeAction.busy}
                onClick={deleteUnit}
              >
                Delete unit
              </button>
            </div>
          </>
        )}
      </ConfirmDialog>
    </PageFrame>
  );
}
