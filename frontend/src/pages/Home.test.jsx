import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import Home from './Home.jsx';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function answer(status, body) {
  const fetchMock = vi.fn().mockResolvedValue({ ok: status < 400, status, json: async () => body });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

test('shows the API and database status from the health endpoint', async () => {
  const fetchMock = answer(200, { status: 'ok', database: 'ok' });

  render(<Home />);

  expect((await screen.findAllByText('ok')).length).toBe(2);
  expect(fetchMock).toHaveBeenCalledWith('/api/health/', expect.anything());
});

test('shows that the database is unavailable when the API answers 503', async () => {
  answer(503, { status: 'error', database: 'unavailable' });

  render(<Home />);

  expect(await screen.findByText('unavailable')).toBeTruthy();
  expect(screen.getByText('error')).toBeTruthy();
});

test('shows unreachable when the API does not answer', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('network error')));

  render(<Home />);

  expect(await screen.findByText('unreachable')).toBeTruthy();
});

test('shows unreachable when the proxy answers with an error', async () => {
  answer(502, {});

  render(<Home />);

  expect(await screen.findByText('unreachable')).toBeTruthy();
});
