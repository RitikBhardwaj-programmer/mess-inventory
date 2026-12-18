import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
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

afterEach(cleanup);

function makeClient(apiHandler) {
  return {
    refresh: vi.fn().mockResolvedValue(STORE),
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
      </MemoryRouter>
    </AuthProvider>,
  );
}

describe('Receipt form (AC1 & request_id)', () => {
  test('only the Admin adds items: no New item button, a hint instead', async () => {
    const client = makeClient(async (path) => {
      if (path.startsWith('/api/vendors/')) return [{ id: 5, name: 'Sharma Traders' }];
      if (path.startsWith('/api/items/')) {
        return [
          { id: 1, name: 'Rice', category: 1, unit: 1, unit_code: 'kg', allows_decimal: true },
        ];
      }
      throw new Error(`Unexpected ${path}`);
    });

    open('/store/receipts/new', client);
    await screen.findByRole('option', { name: 'Rice (kg)' });
    expect(screen.queryByRole('button', { name: 'New item' })).toBeNull();
    expect(screen.getByText('Item missing from the list? Ask the Admin to add it.')).toBeTruthy();
  });

  test('the bill is checked, then uploaded to the first saved row after the save', async () => {
    const calls = [];
    const client = makeClient(async (path, init) => {
      if (path.startsWith('/api/vendors/')) return [{ id: 5, name: 'Sharma Traders' }];
      if (path.startsWith('/api/items/')) {
        return [
          { id: 1, name: 'Rice', category: 1, unit: 1, unit_code: 'kg', allows_decimal: true },
        ];
      }
      if (init?.method === 'POST') {
        calls.push([path, init.body]);
        if (path === '/api/stock/receipts/') return { movements: [{ id: 41 }, { id: 42 }] };
        if (path === '/api/stock/movements/41/bill/') return { filename: 'bill.pdf' };
      }
      throw new Error(`Unexpected ${path}`);
    });

    open('/store/receipts/new', client);
    await screen.findByRole('option', { name: 'Sharma Traders' });
    const billInput = screen.getByLabelText(/Vendor bill or challan/);

    // A wrong type is refused before anything is sent.
    const text = new File(['hello'], 'notes.txt', { type: 'text/plain' });
    fireEvent.change(billInput, { target: { files: [text] } });
    expect(screen.getByText('Choose a PDF, JPG or PNG file.')).toBeTruthy();

    const pdf = new File(['%PDF-1.4'], 'bill.pdf', { type: 'application/pdf' });
    fireEvent.change(billInput, { target: { files: [pdf] } });
    expect(screen.queryByText('Choose a PDF, JPG or PNG file.')).toBeNull();

    fireEvent.change(screen.getByLabelText('Vendor'), { target: { value: '5' } });
    fireEvent.change(screen.getByLabelText('Item (row 1)'), { target: { value: '1' } });
    fireEvent.change(screen.getByLabelText('Quantity (kg)'), { target: { value: '10' } });
    fireEvent.submit(screen.getByRole('button', { name: 'Save receipt' }).closest('form'));

    await screen.findByText('Saved receipt (2 row(s)). Bill attached.');
    expect(calls.map(([path]) => path)).toEqual([
      '/api/stock/receipts/',
      '/api/stock/movements/41/bill/',
    ]);
    const sent = calls[1][1];
    expect(sent).toBeInstanceOf(FormData);
    expect(sent.get('file').name).toBe('bill.pdf');
  });

  test('when the bill upload fails, the receipt stays saved and the notice says where to attach', async () => {
    const client = makeClient(async (path, init) => {
      if (path.startsWith('/api/vendors/')) return [{ id: 5, name: 'Sharma Traders' }];
      if (path.startsWith('/api/items/')) {
        return [
          { id: 1, name: 'Rice', category: 1, unit: 1, unit_code: 'kg', allows_decimal: true },
        ];
      }
      if (path === '/api/stock/receipts/') return { movements: [{ id: 41 }] };
      if (path === '/api/stock/movements/41/bill/' && init?.method === 'POST') {
        throw new ApiError(400, { file: ['Only PDF, JPG and PNG files are accepted.'] });
      }
      throw new Error(`Unexpected ${path}`);
    });

    open('/store/receipts/new', client);
    await screen.findByRole('option', { name: 'Sharma Traders' });
    const pdf = new File(['%PDF-1.4'], 'bill.pdf', { type: 'application/pdf' });
    fireEvent.change(screen.getByLabelText(/Vendor bill or challan/), { target: { files: [pdf] } });
    fireEvent.change(screen.getByLabelText('Vendor'), { target: { value: '5' } });
    fireEvent.change(screen.getByLabelText('Item (row 1)'), { target: { value: '1' } });
    fireEvent.change(screen.getByLabelText('Quantity (kg)'), { target: { value: '10' } });
    fireEvent.submit(screen.getByRole('button', { name: 'Save receipt' }).closest('form'));

    await screen.findByText(/Saved receipt \(1 row\(s\)\)\. The bill was not attached/);
  });

  test('failed save keeps the same request_id and successful save creates a new one', async () => {
    const sentIds = [];
    let shouldFail = true;
    const client = makeClient(async (path, init) => {
      if (path.startsWith('/api/vendors/')) return [{ id: 5, name: 'Sharma Traders' }];
      if (path.startsWith('/api/items/')) {
        return [
          { id: 1, name: 'Rice', category: 1, unit: 1, unit_code: 'kg', allows_decimal: true },
        ];
      }
      if (path === '/api/categories/') return [{ id: 1, name: 'Grains' }];
      if (path === '/api/units/') return [{ id: 1, code: 'kg', name: 'Kilogram' }];
      if (path === '/api/stock/receipts/' && init?.method === 'POST') {
        sentIds.push(init.body.request_id);
        if (shouldFail) throw new ApiError(400, { detail: 'Failed once' });
        return { movements: [{ id: 99 }] };
      }
      throw new Error(`Unexpected ${path}`);
    });

    open('/store/receipts/new', client);
    await screen.findByRole('option', { name: 'Sharma Traders' });

    fireEvent.change(screen.getByLabelText('Vendor'), { target: { value: '5' } });
    fireEvent.change(screen.getByLabelText('Item (row 1)'), { target: { value: '1' } });
    fireEvent.change(screen.getByLabelText('Quantity (kg)'), { target: { value: '10' } });

    const form = screen.getByRole('button', { name: 'Save receipt' }).closest('form');
    fireEvent.submit(form);
    await screen.findByText('Failed once');

    shouldFail = false;
    fireEvent.submit(form);
    await screen.findByText('Saved receipt (1 row(s)).');

    expect(sentIds).toHaveLength(2);
    expect(sentIds[0]).toBe(sentIds[1]);

    // Third save gets a fresh request_id.
    fireEvent.change(screen.getByLabelText('Item (row 1)'), { target: { value: '1' } });
    fireEvent.change(screen.getByLabelText('Quantity (kg)'), { target: { value: '5' } });
    fireEvent.submit(form);
    await waitFor(() => expect(sentIds).toHaveLength(3));
    expect(sentIds[2]).not.toBe(sentIds[1]);
  });

  test('a double click / rapid second submit sends only one request', async () => {
    let resolveSave;
    let postCount = 0;
    const client = makeClient(async (path, init) => {
      if (path.startsWith('/api/vendors/')) return [{ id: 5, name: 'Sharma Traders' }];
      if (path.startsWith('/api/items/')) {
        return [
          { id: 1, name: 'Rice', category: 1, unit: 1, unit_code: 'kg', allows_decimal: true },
        ];
      }
      if (path === '/api/categories/') return [{ id: 1, name: 'Grains' }];
      if (path === '/api/units/') return [{ id: 1, code: 'kg', name: 'Kilogram' }];
      if (path === '/api/stock/receipts/' && init?.method === 'POST') {
        postCount += 1;
        return new Promise((resolve) => {
          resolveSave = () => resolve({ movements: [{ id: 101 }] });
        });
      }
      throw new Error(`Unexpected ${path}`);
    });

    open('/store/receipts/new', client);
    await screen.findByRole('option', { name: 'Sharma Traders' });

    fireEvent.change(screen.getByLabelText('Vendor'), { target: { value: '5' } });
    fireEvent.change(screen.getByLabelText('Item (row 1)'), { target: { value: '1' } });
    fireEvent.change(screen.getByLabelText('Quantity (kg)'), { target: { value: '10' } });

    const form = screen.getByRole('button', { name: 'Save receipt' }).closest('form');
    fireEvent.submit(form);
    fireEvent.submit(form);

    await waitFor(() => expect(postCount).toBe(1));
    resolveSave();
    await screen.findByText('Saved receipt (1 row(s)).');
    expect(postCount).toBe(1);
  });
});

describe('Store returns dispute', () => {
  test('dispute requires a note', async () => {
    const client = makeClient(async (path) => {
      if (path.startsWith('/api/stock/movements/')) {
        return {
          count: 1,
          results: [
            {
              id: 21,
              date: '2026-12-16',
              mess_name: 'Mess A',
              item_name: 'Rice',
              quantity: '5.000',
              unit_code: 'kg',
              status: 'PENDING',
              note: '',
            },
          ],
        };
      }
      return [];
    });

    open('/store/returns', client);
    fireEvent.click(await screen.findByRole('button', { name: 'Dispute' }));
    const dialog = screen
      .getByRole('heading', { level: 2, name: 'Dispute return #21' })
      .closest('dialog');
    expect(within(dialog).getByLabelText('Reason for dispute').required).toBe(true);
  });
});

describe('Correct button visibility for Store Manager', () => {
  test('hides Correct on reversals, reversed rows and issues', async () => {
    const client = makeClient(async (path) => {
      if (path === '/api/stock/movements/1/') {
        return {
          id: 1,
          type: 'RECEIPT',
          item: 1,
          item_name: 'Rice',
          unit_code: 'kg',
          quantity: '10.000',
          mess: null,
          mess_name: null,
          vendor: 5,
          vendor_name: 'Sharma Traders',
          date: '2026-12-16',
          status: '',
          disputed_issue: null,
          reversed_by: null,
          created_by_name: 'Asha',
          created_at: '2026-12-16T06:00:00Z',
          events: [],
        };
      }
      if (path === '/api/stock/movements/2/') {
        return {
          id: 2,
          type: 'ISSUE',
          item: 1,
          item_name: 'Rice',
          unit_code: 'kg',
          quantity: '5.000',
          mess: 7,
          mess_name: 'Mess A',
          date: '2026-12-16',
          status: 'ACCEPTED',
          disputed_issue: null,
          reversed_by: null,
          created_by_name: 'Asha',
          created_at: '2026-12-16T06:00:00Z',
          events: [],
        };
      }
      if (path === '/api/stock/movements/3/') {
        return {
          id: 3,
          type: 'REVERSAL',
          item: 1,
          item_name: 'Rice',
          unit_code: 'kg',
          quantity: '10.000',
          mess: null,
          date: '2026-12-16',
          status: '',
          disputed_issue: null,
          reversed_by: null,
          created_by_name: 'Asha',
          created_at: '2026-12-16T06:00:00Z',
          events: [],
        };
      }
      return [];
    });

    open('/store/history/1', client);
    await screen.findByRole('button', { name: 'Correct' });

    cleanup();
    open('/store/history/2', client);
    await screen.findByText('Mess A');
    expect(screen.queryByRole('button', { name: 'Correct' })).toBeNull();

    cleanup();
    open('/store/history/3', client);
    await screen.findByText('REVERSAL');
    expect(screen.queryByRole('button', { name: 'Correct' })).toBeNull();
  });
});
