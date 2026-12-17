// Behaviour that several screens share: row errors, request IDs, complete lists, load errors.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, test, vi } from 'vitest';
import App from '../App.jsx';
import { AuthProvider } from '../auth/AuthContext.jsx';
import { ApiError } from '../auth/authClient.js';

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
const MESSES = [
  { id: 7, name: 'Jhelum Mess', is_active: true },
  { id: 8, name: 'Chenab Mess', is_active: true },
];
const RICE = { id: 1, name: 'Rice', unit_code: 'kg', allows_decimal: true, is_active: true };
const DAL = { ...RICE, id: 2, name: 'Dal' };

afterEach(cleanup);

function open(user, path, apiHandler) {
  const client = {
    refresh: vi.fn().mockResolvedValue(user),
    login: vi.fn(),
    logout: vi.fn().mockResolvedValue(undefined),
    changePassword: vi.fn(),
    request: vi.fn(apiHandler),
    download: vi.fn(),
    setSessionChangeHandler: vi.fn(),
  };
  render(
    <AuthProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </AuthProvider>,
  );
  return client;
}

// Opens the store's issue form; `save` answers the POST.
async function openIssueForm(save) {
  open(STORE, '/store/issues/new', async (path, init) => {
    if (init?.method === 'POST') return save(init.body);
    if (path.startsWith('/api/messes/')) return MESSES;
    if (path.startsWith('/api/items/')) return [RICE, DAL];
    if (path.startsWith('/api/stock/balances/')) return [];
    throw new Error(`Unexpected ${path}`);
  });
  await screen.findByRole('option', { name: 'Jhelum Mess' });
  await screen.findByRole('option', { name: 'Rice (kg)' });
  fireEvent.change(screen.getByLabelText('Mess'), { target: { value: '7' } });
  fillRow(1, '1', '5');
}

function fillRow(number, item, quantity) {
  fireEvent.change(screen.getByLabelText(`Item (row ${number})`), { target: { value: item } });
  fireEvent.change(screen.getAllByLabelText(/^Quantity \(/)[number - 1], {
    target: { value: quantity },
  });
}

function submit(buttonName) {
  fireEvent.submit(screen.getByRole('button', { name: buttonName }).closest('form'));
}

describe('row errors', () => {
  test('stay with their row when an earlier row is removed, and go away on a change', async () => {
    await openIssueForm(async () => {
      throw new ApiError(400, { rows: { 1: { quantity: ['Only 3 kg in stock.'] } } });
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add row' }));
    fillRow(2, '2', '9');
    submit('Save issue');
    await screen.findByText('Only 3 kg in stock.');

    fireEvent.click(screen.getAllByRole('button', { name: 'Remove' })[0]);
    const quantity = screen.getByLabelText(/^Quantity \(kg\)/);
    expect(quantity.value).toBe('9');
    expect(quantity.closest('label').textContent).toContain('Only 3 kg in stock.');

    fireEvent.change(quantity, { target: { value: '3' } });
    expect(screen.queryByText('Only 3 kg in stock.')).toBeNull();
    expect(screen.queryByText('Check the marked rows below.')).toBeNull();
  });

  test('of one mess do not show for another mess', async () => {
    open(ADMIN, '/admin/entries/new?kind=consumption', async (path, init) => {
      if (init?.method === 'POST') {
        throw new ApiError(400, { rows: { 0: { quantity: ['Only 3 kg in stock.'] } } });
      }
      if (path === '/api/messes/') return MESSES;
      if (path.startsWith('/api/stock/balances/')) {
        return [
          { item: 1, item_name: 'Rice', unit_code: 'kg', allows_decimal: true, balance: '3.000' },
        ];
      }
      if (path.startsWith('/api/stock/movements/')) return { count: 0, results: [] };
      return [];
    });
    fireEvent.change(await screen.findByLabelText('Used (kg)'), { target: { value: '9' } });
    submit('Save consumption');
    await screen.findByText('Only 3 kg in stock.');

    fireEvent.change(screen.getByLabelText('Mess'), { target: { value: '8' } });
    await screen.findByLabelText('Used (kg)');
    expect(screen.queryByText('Only 3 kg in stock.')).toBeNull();
  });
});

describe('request ID', () => {
  test('repeats after a lost answer and changes after the server calls it used', async () => {
    const ids = [];
    await openIssueForm(async (body) => {
      ids.push(body.request_id);
      if (ids.length === 1) throw new TypeError('Failed to fetch');
      if (ids.length === 2) {
        throw new ApiError(400, { request_id: ['This ID was already used for another entry.'] });
      }
      return { movements: [{ id: 90 }] };
    });

    submit('Save issue');
    await screen.findByText(/Check your connection/);
    submit('Save issue');
    await screen.findByText(/Check the history before you save again/);
    submit('Save issue');
    await screen.findByText(/Saved issue/);

    expect(ids[1]).toBe(ids[0]);
    expect(ids[2]).not.toBe(ids[0]);
  });
});

describe('lists longer than one page', () => {
  test('mess home shows every pending issue, also when one is accepted meanwhile', async () => {
    let all = Array.from({ length: 60 }, (_, i) => ({
      id: i + 1,
      date: '2026-12-16',
      item_name: `Item ${i + 1}`,
      quantity: '1.000',
      unit_code: 'kg',
    }));
    open(MESS, '/mess', async (path) => {
      if (path.includes('type=ISSUE')) {
        const page = Number(new URLSearchParams(path.split('?')[1]).get('page') || 1);
        const answer = { count: all.length, results: all.slice((page - 1) * 50, page * 50) };
        all = all.filter((row) => row.id !== 1); // Someone accepts issue 1 after the first page.
        return answer;
      }
      if (path.includes('type=CONSUME')) return { count: 0, results: [] };
      return [];
    });

    await screen.findByRole('button', { name: 'Accept all (59)' });
    expect(screen.getByText('Item 51')).toBeTruthy(); // It moved from page 2 to page 1.
    expect(screen.getByText('Item 60')).toBeTruthy();
  });
});

describe('reports', () => {
  test('show why the dates are wrong, and keep the filters for another report', async () => {
    open(
      ADMIN,
      '/admin/reports/issues?date_from=2026-12-16&date_to=2026-12-01&mess=7',
      async (path) => {
        if (path.startsWith('/api/reports/')) {
          throw new ApiError(400, { date_from: ['Start date cannot be after end date.'] });
        }
        return path === '/api/messes/' ? MESSES : [];
      },
    );

    await screen.findByText('Date from: Start date cannot be after end date.');
    const query = 'date_from=2026-12-16&date_to=2026-12-01';
    const href = (name) => screen.getByRole('link', { name }).getAttribute('href');
    expect(href('Consumption')).toBe(`/admin/reports/consumption?${query}&mess=7`);
    expect(href('Losses')).toBe(`/admin/reports/losses?${query}&location=7`);
  });
});

describe('temporary password', () => {
  test('says so when the browser refuses to copy', async () => {
    // jsdom has no clipboard, like a page without HTTPS.
    expect(navigator.clipboard).toBeUndefined();
    open(ADMIN, '/admin/users', async (path, init) => {
      if (path.endsWith('/reset-password/') && init?.method === 'POST') {
        return { email: MESS.email, temporary_password: 'shown-once' };
      }
      if (path.startsWith('/api/users/')) {
        return { count: 1, results: [{ ...MESS, is_active: true }] };
      }
      return MESSES;
    });

    fireEvent.click(await screen.findByRole('button', { name: /Reset password/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Copy' }));
    await screen.findByText(/Could not copy/);
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Copied' })).toBeNull());
  });
});
