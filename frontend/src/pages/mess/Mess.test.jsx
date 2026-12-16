import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, test, vi } from 'vitest';
import App from '../../App.jsx';
import { AuthProvider } from '../../auth/AuthContext.jsx';
import { ApiError } from '../../auth/authClient.js';

const MESS = {
  id: 3,
  email: 'ravi@nitsri.ac.in',
  role: 'MESS_MANAGER',
  mess: 7,
  mess_name: 'Jhelum Mess',
  must_change_password: false,
};

afterEach(cleanup);

function makeClient(apiHandler) {
  return {
    refresh: vi.fn().mockResolvedValue(MESS),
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

describe('Mess Home', () => {
  test('Accept all sends one request per pending issue and reports results', async () => {
    const accepted = [];
    const client = makeClient(async (path, init) => {
      if (path.includes('type=ISSUE&status=PENDING')) {
        return {
          count: 2,
          results: [
            { id: 11, date: '2026-12-16', item_name: 'Rice', quantity: '10.000', unit_code: 'kg' },
            { id: 12, date: '2026-12-16', item_name: 'Dal', quantity: '5.000', unit_code: 'kg' },
          ],
        };
      }
      if (path.includes('type=CONSUME')) return { count: 0, results: [] };
      if (path.startsWith('/api/stock/balances/')) return [];
      if (path.endsWith('/accept/') && init?.method === 'POST') {
        accepted.push(path);
        return { id: Number(path.split('/')[4]), status: 'ACCEPTED' };
      }
      throw new Error(`Unexpected ${path}`);
    });

    open('/mess', client);
    await screen.findByText(/Today's consumption is not entered yet/);
    fireEvent.click(await screen.findByRole('button', { name: 'Accept all (2)' }));

    await screen.findByText('#11 (Rice): Accepted');
    expect(accepted).toEqual(['/api/stock/issues/11/accept/', '/api/stock/issues/12/accept/']);

    fireEvent.click(screen.getAllByRole('button', { name: 'Dispute' })[0]);
    const dialog = screen
      .getByRole('heading', { level: 2, name: 'Dispute issue #11' })
      .closest('dialog');
    expect(within(dialog).getByLabelText('Reason for dispute').required).toBe(true);
  });
});

describe('Daily consumption (AC5)', () => {
  test('existing entry has no input, empty/zero lines are skipped and row errors match item', async () => {
    let sentBody = null;
    const client = makeClient(async (path, init) => {
      if (path.startsWith('/api/stock/balances/')) {
        return [
          {
            item: 1,
            item_name: 'Apples',
            unit_code: 'kg',
            allows_decimal: true,
            balance: '10.000',
          },
          { item: 2, item_name: 'Dal', unit_code: 'kg', allows_decimal: true, balance: '20.000' },
          { item: 3, item_name: 'Rice', unit_code: 'kg', allows_decimal: true, balance: '5.000' },
        ];
      }
      if (path.includes('type=CONSUME')) {
        return {
          count: 1,
          results: [
            {
              id: 50,
              type: 'CONSUME',
              item: 1,
              item_name: 'Apples',
              unit_code: 'kg',
              quantity: '2.000',
              date: '2026-12-16',
              reversed_by: null,
            },
          ],
        };
      }
      if (path === '/api/stock/consumption/' && init?.method === 'POST') {
        sentBody = init.body;
        throw new ApiError(400, {
          rows: { 0: { quantity: ['Only 5 kg in stock.'] } },
        });
      }
      throw new Error(`Unexpected ${path}`);
    });

    open('/mess/consumption', client);
    await screen.findByText('Apples');
    expect(screen.getByRole('button', { name: 'Correct' })).toBeTruthy();

    // Only two editable inputs (Dal and Rice; Apples has an existing entry).
    const inputs = screen.getAllByLabelText(/Used \(kg\)/);
    expect(inputs).toHaveLength(2);

    // Leave Dal as "0", enter "8" for Rice -> only Rice should be sent!
    fireEvent.change(inputs[0], { target: { value: '0' } });
    fireEvent.change(inputs[1], { target: { value: '8' } });
    fireEvent.submit(screen.getByRole('button', { name: 'Save consumption' }).closest('form'));

    await waitFor(() => expect(sentBody).not.toBeNull());
    expect(sentBody.rows).toEqual([{ item: 3, quantity: '8' }]);
    // Error must appear under Rice's line.
    expect(await screen.findByText('Only 5 kg in stock.')).toBeTruthy();
    expect(inputs[1].value).toBe('8');
  });
});

describe('Mess history Correct visibility', () => {
  test('shows Correct for consumption/wastage and hides for accepted issue', async () => {
    const client = makeClient(async (path) => {
      if (path === '/api/stock/movements/1/') {
        return {
          id: 1,
          type: 'CONSUME',
          item: 1,
          item_name: 'Rice',
          unit_code: 'kg',
          quantity: '4.000',
          mess: 7,
          mess_name: 'Jhelum Mess',
          date: '2026-12-16',
          status: '',
          reversed_by: null,
          created_by_name: 'Ravi',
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
          quantity: '10.000',
          mess: 7,
          mess_name: 'Jhelum Mess',
          date: '2026-12-16',
          status: 'ACCEPTED',
          reversed_by: null,
          created_by_name: 'Asha',
          created_at: '2026-12-16T06:00:00Z',
          events: [],
        };
      }
      return [];
    });

    open('/mess/history/1', client);
    await screen.findByRole('button', { name: 'Correct' });

    cleanup();
    open('/mess/history/2', client);
    await screen.findByText('Jhelum Mess');
    expect(screen.queryByRole('button', { name: 'Correct' })).toBeNull();
  });

  test('CorrectDialog keeps replacement.reason error on Entry reason separate from Correction reason', async () => {
    const client = makeClient(async (path, init) => {
      if (path === '/api/stock/movements/9/') {
        return {
          id: 9,
          type: 'WASTE',
          item: 1,
          item_name: 'Rice',
          unit_code: 'kg',
          quantity: '2.000',
          mess: 7,
          mess_name: 'Jhelum Mess',
          date: '2026-12-16',
          status: '',
          reason: 'Rats',
          reversed_by: null,
          created_by_name: 'Ravi',
          created_at: '2026-12-16T06:00:00Z',
          events: [],
        };
      }
      if (path === '/api/items/') {
        return [{ id: 1, name: 'Rice', unit_code: 'kg', is_active: true }];
      }
      if (path === '/api/stock/movements/9/correct/' && init?.method === 'POST') {
        throw new ApiError(400, {
          reason: ['Top reason error'],
          replacement: { reason: ['Entry reason blank'] },
        });
      }
      return [];
    });

    open('/mess/history/9', client);
    fireEvent.click(await screen.findByRole('button', { name: 'Correct' }));

    const dialog = screen
      .getByRole('heading', { level: 2, name: 'Correct entry #9' })
      .closest('dialog');
    const modal = within(dialog);
    fireEvent.change(modal.getByLabelText('Entry reason'), { target: { value: '   ' } });
    fireEvent.change(modal.getByLabelText('Correction reason'), { target: { value: 'Fix' } });
    fireEvent.submit(modal.getByRole('button', { name: 'Save correction' }).closest('form'));

    await modal.findByText('Entry reason blank');
    expect(modal.getByText('Top reason error')).toBeTruthy();
  });
});
