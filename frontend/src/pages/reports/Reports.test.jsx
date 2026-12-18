import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, test, vi } from 'vitest';
import App from '../../App.jsx';
import { AuthProvider } from '../../auth/AuthContext.jsx';
import { ApiError } from '../../auth/authClient.js';

const STORE = {
  id: 2,
  email: 'asha@nitsri.ac.in',
  role: 'STORE_MANAGER',
  must_change_password: false,
};
const MESS = {
  id: 3,
  email: 'ravi@nitsri.ac.in',
  role: 'MESS_MANAGER',
  mess: 7,
  mess_name: 'Jhelum Mess',
  must_change_password: false,
};
const ADMIN = { id: 1, email: 'admin@nitsri.ac.in', role: 'ADMIN', must_change_password: false };

const EMPTY_REPORT = {
  title: 'Some Report',
  date_from: '2026-12-01',
  date_to: '2026-12-16',
  filters: [],
  notes: [],
  sections: [{ title: '', columns: [], rows: [] }],
};

afterEach(cleanup);

function makeClient(user, apiHandler, downloadHandler = vi.fn()) {
  return {
    refresh: vi.fn().mockResolvedValue(user),
    login: vi.fn(),
    logout: vi.fn().mockResolvedValue(undefined),
    changePassword: vi.fn(),
    request: vi.fn(apiHandler),
    download: vi.fn(downloadHandler),
    setSessionChangeHandler: vi.fn(),
  };
}

function open(path, client) {
  render(
    <AuthProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </AuthProvider>,
  );
}

function reportCalls(client) {
  return client.request.mock.calls
    .map(([path]) => path)
    .filter((p) => p.startsWith('/api/reports/'));
}

const DATES = 'date_from=2026-12-01&date_to=2026-12-16';

describe('Reports for the managers', () => {
  test('the Store Manager sees issues, item ledger and losses, always of the store', async () => {
    const client = makeClient(STORE, async (path) => {
      if (path.startsWith('/api/reports/')) return EMPTY_REPORT;
      return [];
    });

    open(`/store/reports/losses?${DATES}`, client);
    await screen.findByRole('heading', { level: 1, name: 'Some Report' });

    const links = screen.getAllByRole('link').map((a) => a.textContent);
    expect(links).toEqual(expect.arrayContaining(['Issues', 'Item ledger', 'Losses']));
    expect(links).not.toContain('Consumption');
    expect(links).not.toContain('Issued vs consumed');
    expect(screen.getByText('Location: Store')).toBeTruthy();
    expect(screen.queryByLabelText('Location')).toBeNull();
    expect(reportCalls(client)).toEqual([`/api/reports/losses/?${DATES}&location=store`]);
    expect(screen.getByRole('link', { name: 'Item ledger' }).getAttribute('href')).toBe(
      `/store/reports/item-ledger?${DATES}&location=store`,
    );
  });

  test('the Store Manager cannot open the consumption report: issues are shown instead', async () => {
    const client = makeClient(STORE, async (path) =>
      path.startsWith('/api/reports/') ? EMPTY_REPORT : [],
    );
    open(`/store/reports/consumption?${DATES}`, client);
    await screen.findByRole('heading', { level: 1, name: 'Some Report' });
    expect(reportCalls(client)).toEqual([`/api/reports/issues/?${DATES}`]);
  });

  test('the Mess Manager sees all five reports of their own mess, with no mess to choose', async () => {
    const client = makeClient(MESS, async (path) => {
      if (path === '/api/messes/') throw new Error('The Mess Manager needs no mess list');
      if (path.startsWith('/api/reports/')) return EMPTY_REPORT;
      return [];
    });

    open(`/mess/reports/consumption?${DATES}&mess=9`, client);
    await screen.findByRole('heading', { level: 1, name: 'Some Report' });
    const reportLinks = screen
      .getAllByRole('link')
      .filter((a) => a.getAttribute('href').startsWith('/mess/reports/'))
      .map((a) => a.textContent);
    expect(reportLinks).toEqual([
      'Issues',
      'Consumption',
      'Issued vs consumed',
      'Item ledger',
      'Losses',
    ]);
    expect(client.request.mock.calls.some(([path]) => path === '/api/messes/')).toBe(false);
    expect(screen.queryByLabelText('Mess')).toBeNull();
    // A mess in the address is never sent: the server uses the manager's own mess.
    expect(reportCalls(client)).toEqual([`/api/reports/consumption/?${DATES}`]);

    fireEvent.click(screen.getByRole('link', { name: 'Losses' }));
    await waitFor(() =>
      expect(reportCalls(client)).toContain(`/api/reports/losses/?${DATES}&location=7`),
    );
    expect(screen.getByText('Location: your mess')).toBeTruthy();
  });

  test('both managers have a Reports link in the menu', async () => {
    for (const user of [STORE, MESS]) {
      const client = makeClient(user, async (path) =>
        path.startsWith('/api/reports/') ? EMPTY_REPORT : [],
      );
      open(user === STORE ? '/store/stock' : '/mess/stock', client);
      const link = await screen.findByRole('link', { name: 'Reports' });
      expect(link.getAttribute('href')).toBe(user === STORE ? '/store/reports' : '/mess/reports');
      cleanup();
    }
  });
});

const RECEIPT = {
  id: 41,
  type: 'RECEIPT',
  item_name: 'Rice',
  unit_code: 'kg',
  quantity: '10.000',
  mess_name: null,
  date: '2026-12-16',
  status: null,
  vendor_name: 'Sharma Traders',
  invoice_no: '',
  takes_bill: true,
  reason: '',
  note: '',
  reverses: null,
  reversed_by: null,
  created_by_name: 'Asha',
  created_at: '2026-12-16T10:00:00Z',
  events: [],
};

describe('Bill on the entry page', () => {
  test('the Store Manager attaches a bill to a receipt that has none', async () => {
    let hasBill = false;
    const client = makeClient(STORE, async (path, init) => {
      if (path === '/api/stock/movements/41/') return { ...RECEIPT, has_bill: hasBill };
      if (path === '/api/stock/movements/41/bill/' && init?.method === 'POST') {
        hasBill = true;
        return { filename: 'bill.pdf' };
      }
      throw new Error(`Unexpected ${path}`);
    });

    open('/store/history/41', client);
    const attach = await screen.findByRole('button', { name: 'Attach bill' });
    expect(attach.disabled).toBe(true);

    const pdf = new File(['%PDF-1.4'], 'bill.pdf', { type: 'application/pdf' });
    fireEvent.change(screen.getByLabelText('Bill file'), { target: { files: [pdf] } });
    fireEvent.click(attach);

    await screen.findByText('Bill attached.');
    await screen.findByRole('button', { name: 'Download bill' });
    const post = client.request.mock.calls.find(([, init]) => init?.method === 'POST');
    expect(post[1].body.get('file').name).toBe('bill.pdf');
  });

  test('the Admin downloads the bill and cannot attach one', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:bill');
    URL.revokeObjectURL = vi.fn();
    const client = makeClient(
      ADMIN,
      async (path) => {
        if (path === '/api/stock/movements/41/') return { ...RECEIPT, has_bill: true };
        throw new Error(`Unexpected ${path}`);
      },
      async () => ({ blob: new Blob(['%PDF']), filename: 'bill.pdf' }),
    );

    open('/admin/history/41', client);
    fireEvent.click(await screen.findByRole('button', { name: 'Download bill' }));
    await waitFor(() =>
      expect(client.download).toHaveBeenCalledWith('/api/stock/movements/41/bill/'),
    );
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:bill');
  });

  test('without a bill the Admin sees "None attached"', async () => {
    const client = makeClient(ADMIN, async () => ({ ...RECEIPT, has_bill: false }));
    open('/admin/history/41', client);
    await screen.findByText('None attached');
    expect(screen.queryByRole('button', { name: 'Attach bill' })).toBeNull();
  });

  test('a row from a correction offers no attach: the bill stays on the original', async () => {
    const client = makeClient(STORE, async () => ({
      ...RECEIPT,
      has_bill: false,
      takes_bill: false,
    }));
    open('/store/history/41', client);
    await screen.findByText(/Kept on the original receipt/);
    expect(screen.queryByRole('button', { name: 'Attach bill' })).toBeNull();
  });

  test('a bill attached meanwhile (409) reloads the row and shows the download', async () => {
    let hasBill = false;
    const client = makeClient(STORE, async (path, init) => {
      if (path === '/api/stock/movements/41/') return { ...RECEIPT, has_bill: hasBill };
      if (init?.method === 'POST') {
        hasBill = true; // Another tab attached one first.
        throw new ApiError(409, { detail: 'This receipt already has a bill.' });
      }
      throw new Error(`Unexpected ${path}`);
    });

    open('/store/history/41', client);
    const pdf = new File(['%PDF-1.4'], 'bill.pdf', { type: 'application/pdf' });
    fireEvent.change(await screen.findByLabelText('Bill file'), { target: { files: [pdf] } });
    fireEvent.click(screen.getByRole('button', { name: 'Attach bill' }));

    await screen.findByText('This receipt already has a bill.');
    await screen.findByRole('button', { name: 'Download bill' });
    expect(screen.queryByRole('button', { name: 'Attach bill' })).toBeNull();
  });
});
