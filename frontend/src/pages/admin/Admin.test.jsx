import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, test, vi } from 'vitest';
import App from '../../App.jsx';
import { AuthProvider } from '../../auth/AuthContext.jsx';

const ADMIN = { id: 1, email: 'boss@nitsri.ac.in', role: 'ADMIN', must_change_password: false };

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function makeClient(apiHandler, downloadHandler) {
  return {
    refresh: vi.fn().mockResolvedValue(ADMIN),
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

describe('Disputes resolution', () => {
  test('every resolve action requires a note and resolve-loss sends request_id and received_quantity', async () => {
    let resolvedBody = null;
    let resolvedUrl = null;
    const client = makeClient(async (path, init) => {
      if (path.startsWith('/api/stock/movements/?status=DISPUTED')) {
        return {
          count: 1,
          results: [
            {
              id: 41,
              type: 'ISSUE',
              date: '2026-12-15',
              mess_name: 'Jhelum Mess',
              item_name: 'Rice',
              quantity: '60.000',
              unit_code: 'kg',
              created_by_name: 'Asha',
              note: 'Sent 60 kg',
              events: [{ to_status: 'DISPUTED', actor_name: 'Ravi', note: 'Only 50 kg arrived' }],
            },
          ],
        };
      }
      if (path.endsWith('/resolve-loss/') && init?.method === 'POST') {
        resolvedUrl = path;
        resolvedBody = init.body;
        return { movements: [{ id: 42 }] };
      }
      throw new Error(`Unexpected ${path}`);
    });

    open('/admin/disputes', client);
    await screen.findByText('Only 50 kg arrived');

    fireEvent.click(screen.getByRole('button', { name: 'Lost on the way' }));
    const dialog = screen
      .getByRole('heading', { level: 2, name: 'Resolve issue #41' })
      .closest('dialog');
    const modal = within(dialog);

    const noteInput = modal.getByLabelText('Resolution note');
    expect(noteInput.required).toBe(true);

    fireEvent.change(modal.getByLabelText(/Received quantity/), { target: { value: '0' } });
    fireEvent.change(noteInput, { target: { value: 'Nothing arrived' } });
    fireEvent.submit(modal.getByRole('button', { name: 'Confirm resolution' }).closest('form'));

    await waitFor(() => expect(resolvedBody).not.toBeNull());
    expect(resolvedUrl).toBe('/api/stock/issues/41/resolve-loss/');
    expect(resolvedBody.received_quantity).toBe('0');
    expect(resolvedBody.note).toBe('Nothing arrived');
    expect(resolvedBody.request_id).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Cancel: the store was wrong' }));
    const cancelModal = within(
      screen.getByRole('heading', { level: 2, name: 'Resolve issue #41' }).closest('dialog'),
    );
    expect(cancelModal.getByLabelText('Resolution note').required).toBe(true);
    fireEvent.click(cancelModal.getByRole('button', { name: 'Close' }));

    fireEvent.click(screen.getByRole('button', { name: 'Confirm: the mess was wrong' }));
    const confirmModal = within(
      screen.getByRole('heading', { level: 2, name: 'Resolve issue #41' }).closest('dialog'),
    );
    expect(confirmModal.getByLabelText('Resolution note').required).toBe(true);
  });
});

describe('Reports downloads (AC9)', () => {
  test('download uses the filters of the table on screen, not unsaved draft changes', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:mock-url');
    URL.revokeObjectURL = vi.fn();

    const client = makeClient(
      async (path) => {
        if (path === '/api/messes/') {
          return [{ id: 1, name: 'Mess A', is_active: true }];
        }
        if (path === '/api/items/' || path === '/api/categories/') return [];
        if (path.startsWith('/api/reports/issues/')) {
          return {
            title: 'Issue Report',
            date_from: '2026-12-01',
            date_to: '2026-12-16',
            filters: [],
            notes: ['Disputed issues are not included: 0'],
            sections: [
              {
                title: 'Issues by item and mess',
                columns: [
                  { key: 'item_name', label: 'Item', kind: 'text' },
                  { key: 'total', label: 'Total', kind: 'quantity' },
                ],
                rows: [{ item_name: 'Rice', total: '25.000' }],
              },
            ],
          };
        }
        return [];
      },
      async () => ({ blob: new Blob(['csv']), filename: 'issue-report.csv' }),
    );

    open('/admin/reports/issues?date_from=2026-12-01&date_to=2026-12-16', client);
    await screen.findByText('Rice');

    // Change the draft Mess dropdown WITHOUT clicking "Show report".
    await screen.findByRole('option', { name: 'Mess A' });
    fireEvent.change(screen.getByLabelText('Mess'), { target: { value: '1' } });

    fireEvent.click(screen.getByRole('button', { name: 'CSV' }));
    await waitFor(() => expect(client.download).toHaveBeenCalledOnce());

    const downloadPath = client.download.mock.calls[0][0];
    expect(downloadPath).toBe(
      '/api/reports/issues/?date_from=2026-12-01&date_to=2026-12-16&export=csv',
    );
    expect(downloadPath).not.toContain('mess=1');
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:mock-url');

    // Switching to Item ledger without item/location clears the previous Issue Report title/table.
    fireEvent.click(screen.getByRole('link', { name: 'Item ledger' }));
    await screen.findByRole('heading', { level: 1, name: 'Reports' });
    expect(screen.queryByText('Rice')).toBeNull();
  });
});

describe('Admin accepted handover correction', () => {
  test('Admin sees Correct on accepted issue and gets immediate Accepted message', async () => {
    const client = makeClient(async (path, init) => {
      if (path === '/api/stock/movements/5/') {
        return {
          id: 5,
          type: 'ISSUE',
          item: 1,
          item_name: 'Rice',
          unit_code: 'kg',
          quantity: '40.000',
          mess: 1,
          mess_name: 'Mess A',
          date: '2026-12-16',
          status: 'ACCEPTED',
          reversed_by: null,
          created_by_name: 'Asha',
          created_at: '2026-12-16T06:00:00Z',
          events: [],
        };
      }
      if (path === '/api/items/') {
        return [{ id: 1, name: 'Rice', unit_code: 'kg', is_active: true }];
      }
      if (path === '/api/messes/') {
        return [{ id: 1, name: 'Mess A', is_active: true }];
      }
      if (path === '/api/stock/movements/5/correct/' && init?.method === 'POST') {
        return {
          movements: [
            { id: 6, type: 'REVERSAL' },
            { id: 7, status: 'ACCEPTED' },
          ],
        };
      }
      return [];
    });

    open('/admin/history/5', client);
    fireEvent.click(await screen.findByRole('button', { name: 'Correct' }));

    const dialog = screen
      .getByRole('heading', { level: 2, name: 'Correct entry #5' })
      .closest('dialog');
    const modal = within(dialog);
    fireEvent.change(modal.getByLabelText('Quantity'), { target: { value: '39' } });
    fireEvent.change(modal.getByLabelText('Correction reason'), { target: { value: 'Typo' } });
    fireEvent.submit(modal.getByRole('button', { name: 'Save correction' }).closest('form'));

    await screen.findByText(/Replacement counts at once \(Accepted\)/);
  });
});
