import { useState } from 'react';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { ROLES, useAuth } from '../../auth/AuthContext.jsx';
import { EMAIL_MAX_LENGTH } from '../../auth/authClient.js';
import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import DataTable from '../../components/DataTable.jsx';
import { ErrorList, FieldError, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import Pager from '../../components/Pager.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { collectPageErrors } from '../../lib/errors.js';

const EMPTY_CREATE = {
  email: '',
  first_name: '',
  last_name: '',
  role: 'MESS_MANAGER',
  mess: '',
};

export default function UsersPage() {
  const { user: currentUser, api } = useAuth();
  const [roleFilter, setRoleFilter] = useState('');
  const [messFilter, setMessFilter] = useState('');
  const [activeFilter, setActiveFilter] = useState('');
  const [page, setPage] = useState(1);

  const params = new URLSearchParams();
  params.set('page', String(page));
  if (roleFilter) params.set('role', roleFilter);
  if (messFilter) params.set('mess', messFilter);
  if (activeFilter) params.set('is_active', activeFilter);

  const usersState = useApiGet(`/api/users/?${params.toString()}`);
  const messesState = useApiGet('/api/messes/');
  const formAction = useAction();
  const rowAction = useAction();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_CREATE);
  const [tempPassword, setTempPassword] = useState(null);
  const [copyState, setCopyState] = useState(''); // '' | 'copied' | 'failed'
  const [notice, setNotice] = useState('');

  const messes = messesState.data || [];
  const activeMesses = messes.filter((m) => m.is_active);
  const users = usersState.data?.results || [];
  const totalCount = usersState.data?.count || 0;

  function openCreate() {
    formAction.clear();
    setNotice('');
    setEditing(null);
    setForm({
      ...EMPTY_CREATE,
      mess: activeMesses[0] ? String(activeMesses[0].id) : '',
    });
    setDialogOpen(true);
  }

  function openEdit(target) {
    formAction.clear();
    setNotice('');
    setEditing(target);
    setForm({
      email: target.email,
      first_name: target.first_name || '',
      last_name: target.last_name || '',
      role: target.role,
      mess: target.mess ? String(target.mess) : '',
    });
    setDialogOpen(true);
  }

  async function save(event) {
    event.preventDefault();
    const chosenMess = form.role === 'MESS_MANAGER' && form.mess ? Number(form.mess) : null;

    if (editing) {
      const payload = {};
      if (form.first_name.trim() !== (editing.first_name || '')) {
        payload.first_name = form.first_name.trim();
      }
      if (form.last_name.trim() !== (editing.last_name || '')) {
        payload.last_name = form.last_name.trim();
      }
      if (form.role !== editing.role || chosenMess !== editing.mess) {
        payload.role = form.role;
        payload.mess = chosenMess;
      }
      if (Object.keys(payload).length === 0) {
        setDialogOpen(false);
        return;
      }
      const ok = await formAction.run(() =>
        api(`/api/users/${editing.id}/`, { method: 'PATCH', body: payload }),
      );
      if (ok) {
        setDialogOpen(false);
        setNotice('User updated.');
        usersState.reload();
      }
      return;
    }

    let created = null;
    const ok = await formAction.run(async () => {
      created = await api('/api/users/', {
        method: 'POST',
        body: {
          email: form.email.trim(),
          first_name: form.first_name.trim(),
          last_name: form.last_name.trim(),
          role: form.role,
          mess: chosenMess,
        },
      });
    });
    if (ok && created) {
      setDialogOpen(false);
      setCopyState('');
      setTempPassword({ email: created.email, password: created.temporary_password });
      usersState.reload();
    }
  }

  async function toggleActive(target) {
    setNotice('');
    const endpoint = target.is_active ? 'deactivate' : 'activate';
    const ok = await rowAction.run(() =>
      api(`/api/users/${target.id}/${endpoint}/`, { method: 'POST' }),
    );
    if (ok) {
      setNotice(`${target.email} ${target.is_active ? 'deactivated' : 'activated'}.`);
      usersState.reload();
    }
  }

  async function resetPassword(target) {
    setNotice('');
    let result = null;
    const ok = await rowAction.run(async () => {
      result = await api(`/api/users/${target.id}/reset-password/`, { method: 'POST' });
    });
    if (ok && result) {
      setCopyState('');
      setTempPassword({ email: result.email, password: result.temporary_password });
      usersState.reload();
    }
  }

  function closeTempPassword() {
    setTempPassword(null);
    setCopyState('');
  }

  async function copyPassword() {
    if (!tempPassword) return;
    try {
      await navigator.clipboard.writeText(tempPassword.password);
      setCopyState('copied');
    } catch {
      setCopyState('failed'); // No clipboard access, for example on a page without HTTPS.
    }
  }

  const columns = [
    {
      key: 'name',
      label: 'Name',
      render: (row) => `${row.first_name || ''} ${row.last_name || ''}`.trim() || '—',
    },
    { key: 'email', label: 'Email' },
    {
      key: 'role',
      label: 'Role',
      render: (row) => ROLES[row.role]?.label || row.role,
    },
    {
      key: 'mess_name',
      label: 'Mess',
      render: (row) => row.mess_name || '—',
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
    {
      key: 'actions',
      label: 'Actions',
      render: (row) => (
        <div className="actions">
          <button type="button" className="btn-secondary" onClick={() => openEdit(row)}>
            Edit
          </button>
          <button
            type="button"
            className="btn-secondary"
            disabled={rowAction.busy}
            onClick={() => toggleActive(row)}
          >
            {row.is_active ? 'Deactivate' : 'Activate'}
          </button>
          {row.id !== currentUser.id && (
            <button
              type="button"
              className="btn-secondary"
              disabled={rowAction.busy}
              onClick={() => resetPassword(row)}
            >
              Reset password
            </button>
          )}
        </div>
      ),
    },
  ];

  const pageErrors = collectPageErrors(formAction.errors, formAction.fieldErrors, [
    'email',
    'first_name',
    'last_name',
    'role',
    'mess',
  ]);

  return (
    <PageFrame title="Users">
      <Notice>{notice}</Notice>
      <ErrorList messages={collectPageErrors(rowAction.errors, rowAction.fieldErrors)} />

      <div className="section-head">
        <p className="meta">
          To replace a manager: deactivate the old account, then create the new one.
        </p>
        <button type="button" onClick={openCreate}>
          Add user
        </button>
      </div>

      <div className="filters-bar">
        <label>
          Role
          <select
            value={roleFilter}
            onChange={(e) => {
              setRoleFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All roles</option>
            {Object.entries(ROLES).map(([key, info]) => (
              <option key={key} value={key}>
                {info.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Mess
          <select
            value={messFilter}
            onChange={(e) => {
              setMessFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All messes</option>
            {messes.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Status
          <select
            value={activeFilter}
            onChange={(e) => {
              setActiveFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All</option>
            <option value="true">Active only</option>
            <option value="false">Inactive only</option>
          </select>
        </label>
      </div>

      <DataTable
        columns={columns}
        rows={users}
        loading={usersState.loading}
        error={usersState.error}
        onRetry={usersState.reload}
        emptyText="No users match these filters."
      />
      <Pager page={page} count={totalCount} onPage={setPage} />

      <ConfirmDialog
        open={dialogOpen}
        title={editing ? 'Edit user' : 'Add user'}
        onClose={() => setDialogOpen(false)}
      >
        <form onSubmit={save}>
          {!editing && (
            <label>
              Email
              <input
                type="email"
                maxLength={EMAIL_MAX_LENGTH}
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
              />
              <FieldError messages={formAction.fieldErrors.email} />
            </label>
          )}
          <label>
            First name
            <input
              type="text"
              maxLength={150}
              required
              value={form.first_name}
              onChange={(e) => setForm({ ...form, first_name: e.target.value })}
            />
            <FieldError messages={formAction.fieldErrors.first_name} />
          </label>
          <label>
            Last name
            <input
              type="text"
              maxLength={150}
              value={form.last_name}
              onChange={(e) => setForm({ ...form, last_name: e.target.value })}
            />
            <FieldError messages={formAction.fieldErrors.last_name} />
          </label>
          <label>
            Role
            <select
              value={form.role}
              onChange={(e) =>
                setForm({
                  ...form,
                  role: e.target.value,
                  mess: e.target.value === 'MESS_MANAGER' ? form.mess : '',
                })
              }
            >
              {Object.entries(ROLES).map(([key, info]) => (
                <option key={key} value={key}>
                  {info.label}
                </option>
              ))}
            </select>
            <FieldError messages={formAction.fieldErrors.role} />
          </label>
          {form.role === 'MESS_MANAGER' && (
            <label>
              Mess
              <select
                required
                value={form.mess}
                onChange={(e) => setForm({ ...form, mess: e.target.value })}
              >
                <option value="">Choose a mess</option>
                {messes
                  .filter((m) => m.is_active || String(m.id) === form.mess)
                  .map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                      {m.is_active ? '' : ' (inactive)'}
                    </option>
                  ))}
              </select>
              <FieldError messages={formAction.fieldErrors.mess} />
            </label>
          )}
          <ErrorList messages={pageErrors} />
          <button type="submit" disabled={formAction.busy}>
            Save user
          </button>
        </form>
      </ConfirmDialog>

      <ConfirmDialog
        open={tempPassword !== null}
        title="Temporary password"
        onClose={closeTempPassword}
      >
        {tempPassword && (
          <>
            <p>
              Account: <strong>{tempPassword.email}</strong>
            </p>
            <div className="temp-password-box" data-testid="temporary-password">
              {tempPassword.password}
            </div>
            <p className="meta">You cannot see this again.</p>
            {copyState === 'failed' && (
              <ErrorList messages={['Could not copy. Select the password and copy it yourself.']} />
            )}
            <div className="actions">
              <button type="button" onClick={copyPassword}>
                {copyState === 'copied' ? 'Copied' : 'Copy'}
              </button>
              <button type="button" className="btn-secondary" onClick={closeTempPassword}>
                Done
              </button>
            </div>
          </>
        )}
      </ConfirmDialog>
    </PageFrame>
  );
}
