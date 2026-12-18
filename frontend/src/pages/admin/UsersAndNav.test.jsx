import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, describe, expect, test, vi } from 'vitest';
import App from '../../App.jsx';
import { AuthProvider } from '../../auth/AuthContext.jsx';

const ADMIN = { id: 1, email: 'boss@nitsri.ac.in', role: 'ADMIN', must_change_password: false };
const STORE = { ...ADMIN, id: 2, email: 'asha@nitsri.ac.in', role: 'STORE_MANAGER' };
const MESS = {
  ...ADMIN,
  id: 3,
  email: 'ravi@nitsri.ac.in',
  role: 'MESS_MANAGER',
  mess: 7,
  mess_name: 'Jhelum Mess',
};

afterEach(cleanup);

function Address() {
  return <output data-testid="address">{useLocation().pathname}</output>;
}

function makeClient(user, apiHandler) {
  return {
    refresh: vi.fn().mockResolvedValue(user),
    login: vi.fn(),
    logout: vi.fn().mockResolvedValue(undefined),
    changePassword: vi.fn(),
    request: vi.fn(apiHandler),
    download: vi.fn(),
    setSessionChangeHandler: vi.fn(),
  };
}

function open(path, client) {
  render(
    <AuthProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
        <Address />
      </MemoryRouter>
    </AuthProvider>,
  );
}

describe('navigation and role access (AC10)', () => {
  test('each role sees only its own links and current link has aria-current=page', async () => {
    const client = makeClient(ADMIN, async (path) => {
      if (path === '/api/categories/') return [{ id: 1, name: 'Grains' }];
      return [];
    });
    open('/admin/categories', client);

    await screen.findByRole('heading', { level: 1, name: 'Categories' });
    const nav = screen.getByRole('navigation', { name: 'Main navigation' });
    expect(nav.textContent).toContain('Users');
    expect(nav.textContent).not.toContain('Receive');
    expect(screen.getByRole('link', { name: 'Categories' }).getAttribute('aria-current')).toBe(
      'page',
    );
  });

  test('store manager and mess manager each see only their own nav links', async () => {
    open(
      '/store/units',
      makeClient(STORE, async () => []),
    );
    await screen.findByRole('heading', { level: 1, name: 'Units' });
    const storeNav = screen.getByRole('navigation', { name: 'Main navigation' }).textContent;
    expect(storeNav).toContain('Receive');
    expect(storeNav).not.toContain('Users');
    expect(storeNav).not.toContain('Consumption');

    cleanup();
    open(
      '/mess/stock',
      makeClient(MESS, async () => []),
    );
    await screen.findByRole('heading', { level: 1, name: /stock/i });
    const messNav = screen.getByRole('navigation', { name: 'Main navigation' }).textContent;
    expect(messNav).toContain('Consumption');
    expect(messNav).not.toContain('Receive');
    expect(messNav).not.toContain('Users');
  });

  test('store manager cannot reach admin users page', async () => {
    open(
      '/admin/users',
      makeClient(STORE, async () => []),
    );
    await waitFor(() => expect(screen.getByTestId('address').textContent).toBe('/store'));
  });

  test('mess manager cannot reach store units page', async () => {
    open(
      '/store/units',
      makeClient(MESS, async () => []),
    );
    await waitFor(() => expect(screen.getByTestId('address').textContent).toBe('/mess'));
  });
});

describe('temporary password dialog', () => {
  test('shows temporary password once and removes it when closed', async () => {
    const users = [];
    const client = makeClient(ADMIN, async (path, init) => {
      if (path.startsWith('/api/users/') && (!init || !init.method)) {
        return { count: users.length, next: null, previous: null, results: users };
      }
      if (path === '/api/messes/') {
        return [{ id: 1, name: 'Jhelum Mess', hostel_name: 'Jhelum', is_active: true }];
      }
      if (path === '/api/users/' && init?.method === 'POST') {
        const created = {
          id: 10,
          ...init.body,
          mess_name: 'Jhelum Mess',
          is_active: true,
          temporary_password: 'abcd-efgh-ijkl-mnop',
        };
        users.push(created);
        return created;
      }
      throw new Error(`Unexpected ${path}`);
    });

    open('/admin/users', client);
    await screen.findByRole('heading', { level: 1, name: 'Users' });

    fireEvent.click(screen.getByRole('button', { name: 'Add user' }));
    await screen.findAllByRole('option', { name: 'Jhelum Mess' });
    const dialog = screen.getByRole('heading', { level: 2, name: 'Add user' }).closest('dialog');
    const modal = within(dialog);
    fireEvent.change(modal.getByLabelText('Email'), {
      target: { value: 'new@nitsri.ac.in' },
    });
    fireEvent.change(modal.getByLabelText('First name'), { target: { value: 'Ravi' } });
    fireEvent.change(modal.getByLabelText('Mess'), { target: { value: '1' } });
    fireEvent.submit(modal.getByRole('button', { name: 'Save user' }).closest('form'));

    expect((await screen.findByTestId('temporary-password')).textContent).toBe(
      'abcd-efgh-ijkl-mnop',
    );
    expect(screen.getByText('You cannot see this again.')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Done' }));
    await waitFor(() => expect(screen.queryByText('abcd-efgh-ijkl-mnop')).toBeNull());
  });
});

describe('units access', () => {
  test('only the admin gets Add unit; the store manager sees a read-only list', async () => {
    const unitList = [{ id: 1, code: 'kg', name: 'Kilogram', allows_decimal: true }];
    open(
      '/admin/units',
      makeClient(ADMIN, async () => unitList),
    );
    await screen.findByRole('button', { name: 'Add unit' });

    cleanup();
    open(
      '/store/units',
      makeClient(STORE, async () => unitList),
    );
    await screen.findByText('Kilogram');
    expect(screen.queryByRole('button', { name: 'Add unit' })).toBeNull();
  });
});
