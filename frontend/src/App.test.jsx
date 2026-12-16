import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, describe, expect, test, vi } from 'vitest';
import App from './App.jsx';
import { AuthProvider } from './auth/AuthContext.jsx';
import { ApiError } from './auth/authClient.js';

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

// `user` is the session that the refresh cookie restores, or null.
function fakeClient(user, overrides = {}) {
  return {
    refresh: vi.fn().mockResolvedValue(user),
    login: vi.fn(),
    logout: vi.fn().mockResolvedValue(undefined),
    changePassword: vi.fn(),
    request: vi.fn(async (path) => {
      if (path === '/api/reports/dashboard/') {
        return {
          store_stock: [],
          low_stock_count: 0,
          pending_issues: { count: 0, oldest: [] },
          disputed: { count: 0, oldest: [] },
          pending_returns: { count: 0, oldest: [] },
          messes_without_consumption_yesterday: [],
        };
      }
      return [];
    }),
    download: vi.fn(),
    setSessionChangeHandler: vi.fn(),
    ...overrides,
  };
}

function Address() {
  return <output data-testid="address">{useLocation().pathname}</output>;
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

const heading = (name) => screen.findByRole('heading', { level: 1, name });
const address = () => screen.getByTestId('address').textContent;
const type = (label, value) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name) => fireEvent.click(screen.getByRole('button', { name }));

describe('each role has its own home page', () => {
  test.each([
    [ADMIN, '/admin', 'Admin dashboard'],
    [STORE, '/store', 'Store home'],
    [MESS, '/mess', 'Mess home'],
  ])('%o', async (user, home, title) => {
    open('/', fakeClient(user));

    await heading(title);
    expect(address()).toBe(home);
    expect(document.title).toContain(title);
  });

  test.each([
    [STORE, '/admin', '/store'],
    [MESS, '/store', '/mess'],
    [ADMIN, '/mess', '/admin'],
  ])('another role page sends the user home: %o', async (user, path, home) => {
    open(path, fakeClient(user));

    await waitFor(() => expect(address()).toBe(home));
  });

  test('a mess manager sees the name of their mess', async () => {
    open('/mess', fakeClient(MESS));

    expect(await screen.findByText('Jhelum Mess')).toBeTruthy();
  });
});

describe('login', () => {
  test('an anonymous user logs in and arrives at the home page of the role', async () => {
    const client = fakeClient(null, { login: vi.fn().mockResolvedValue(STORE) });
    open('/', client);
    await heading('Log in');
    expect(address()).toBe('/login');

    type('Email', STORE.email);
    type('Password', 'secret');
    click('Log in');

    await heading('Store home');
    expect(client.login).toHaveBeenCalledWith(STORE.email, 'secret');
  });

  test('shows why the login failed and stays on the page', async () => {
    const error = new ApiError(401, { detail: 'Invalid email or password.' });
    open('/login', fakeClient(null, { login: vi.fn().mockRejectedValue(error) }));
    await heading('Log in');

    type('Email', STORE.email);
    type('Password', 'wrong');
    click('Log in');

    expect((await screen.findByRole('alert')).textContent).toBe('Invalid email or password.');
    expect(address()).toBe('/login');
  });
});

describe('temporary password', () => {
  const TEMPORARY = { ...STORE, must_change_password: true };

  function fill(current, next, repeat) {
    type('Temporary password', current);
    type('New password', next);
    type('Repeat new password', repeat);
    click('Change password');
  }

  test.each(['/', '/store', '/admin'])('%s leads to the change password page', async (path) => {
    open(path, fakeClient(TEMPORARY));

    await heading('Change password');
    expect(address()).toBe('/change-password');
    expect(screen.queryByRole('link', { name: 'Go to your home page' })).toBeNull();
  });

  test('the user reaches the home page after the change', async () => {
    const client = fakeClient(TEMPORARY, { changePassword: vi.fn().mockResolvedValue(STORE) });
    open('/', client);
    await heading('Change password');

    fill('temp', 'My-0wn-password', 'My-0wn-password');
    fireEvent.click(await screen.findByRole('link', { name: 'Go to your home page' }));

    await heading('Store home');
    expect(client.changePassword).toHaveBeenCalledWith('temp', 'My-0wn-password');
  });

  test('two different new passwords are not sent', async () => {
    const client = fakeClient(TEMPORARY);
    open('/', client);
    await heading('Change password');

    fill('temp', 'My-0wn-password', 'My-0wn-passwort');

    expect((await screen.findByRole('alert')).textContent).toContain('do not match');
    expect(client.changePassword).not.toHaveBeenCalled();
  });

  test('shows the password rules that the server reports', async () => {
    const error = new ApiError(400, { new_password: ['This password is too common.'] });
    open('/', fakeClient(TEMPORARY, { changePassword: vi.fn().mockRejectedValue(error) }));
    await heading('Change password');

    fill('temp', 'password', 'password');

    expect((await screen.findByRole('alert')).textContent).toContain('too common');
  });
});

describe('logout', () => {
  test('ends at the login page', async () => {
    const client = fakeClient(ADMIN);
    open('/admin', client);
    await heading('Admin dashboard');

    click('Log out');

    await heading('Log in');
    expect(client.logout).toHaveBeenCalledOnce();
  });

  test('says so when the server did not answer, because the session is still open', async () => {
    const logout = vi.fn().mockRejectedValue(new TypeError('network error'));
    open('/admin', fakeClient(ADMIN, { logout }));
    await heading('Admin dashboard');

    click('Log out');

    expect((await screen.findByRole('alert')).textContent).toContain('still logged in');
    expect(address()).toBe('/admin');
  });
});

test('a session that ended on the server leads to the login page', async () => {
  const client = fakeClient(ADMIN);
  open('/admin', client);
  await heading('Admin dashboard');

  client.setSessionChangeHandler.mock.calls.at(-1)[0](null);

  await heading('Log in');
});
