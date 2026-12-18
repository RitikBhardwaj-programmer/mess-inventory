import { describe, expect, test, vi } from 'vitest';
import { ApiError, createAuthClient, errorMessages } from './authClient.js';

const USER = { id: 1, email: 'asha@nitsri.ac.in', role: 'STORE_MANAGER' };
const OTHER = { id: 2, email: 'ravi@nitsri.ac.in', role: 'ADMIN' };
const LOGIN = '/api/auth/login/';
const REFRESH = '/api/auth/refresh/';
const ME = '/api/auth/me/';

function json(status, body) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status });
}

// A fake server: one handler per path, which gets the request init.
function fakeFetch(routes) {
  return vi.fn(async (path, init) => {
    const handler = routes[path];
    if (!handler) throw new Error(`Unexpected request to ${path}`);
    return handler(init);
  });
}

const calls = (fetchMock, path) => fetchMock.mock.calls.filter(([p]) => p === path);

// Accepts only the given access token, as after the old one ran out.
const accepts = (token, body) => (init) =>
  init.headers.Authorization === `Bearer ${token}`
    ? json(200, body)
    : json(401, { detail: 'expired' });

async function loggedInClient(routes) {
  const fetchImpl = fakeFetch({
    [LOGIN]: () => json(200, { access: 'A1', user: USER }),
    ...routes,
  });
  const client = createAuthClient({ fetchImpl });
  const onChange = vi.fn();
  client.setSessionChangeHandler(onChange);
  await client.login(USER.email, 'pw');
  return { client, fetchImpl, onChange };
}

describe('login', () => {
  test('keeps the access token in memory and sends the CSRF guard header', async () => {
    const { client, fetchImpl } = await loggedInClient({ [ME]: accepts('A1', USER) });

    expect(await client.request(ME)).toEqual(USER);

    const [, loginInit] = calls(fetchImpl, LOGIN)[0];
    expect(loginInit.headers['X-Requested-With']).toBe('XMLHttpRequest');
    expect(loginInit.credentials).toBe('same-origin');
  });

  test('a failed login throws ApiError and leaves no token', async () => {
    const client = createAuthClient({
      fetchImpl: fakeFetch({ [LOGIN]: () => json(401, { detail: 'Invalid' }) }),
    });

    const error = await client.login('a', 'b').catch((e) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(401);
    expect(client.hasAccessToken()).toBe(false);
  });
});

describe('refresh on 401', () => {
  test('refreshes once through the cookie and retries with the new token', async () => {
    const { client, fetchImpl } = await loggedInClient({
      [ME]: accepts('A2', USER),
      [REFRESH]: () => json(200, { access: 'A2', user: USER }),
    });

    expect(await client.request(ME)).toEqual(USER);

    expect(calls(fetchImpl, REFRESH)).toHaveLength(1);
    expect(calls(fetchImpl, REFRESH)[0][1].headers['X-Requested-With']).toBe('XMLHttpRequest');
  });

  test('a file upload is sent as FormData with no JSON type, also after a refresh', async () => {
    const BILL = '/api/stock/movements/41/bill/';
    const { client, fetchImpl } = await loggedInClient({
      [BILL]: accepts('A2', { filename: 'bill.pdf' }),
      [REFRESH]: () => json(200, { access: 'A2', user: USER }),
    });
    const form = new FormData();
    form.append('file', new File(['%PDF-1.4'], 'bill.pdf', { type: 'application/pdf' }));

    expect(await client.request(BILL, { method: 'POST', body: form })).toEqual({
      filename: 'bill.pdf',
    });

    const sent = calls(fetchImpl, BILL);
    expect(sent).toHaveLength(2); // First with the old token, then the retry.
    for (const [, init] of sent) {
      expect(init.body).toBe(form);
      expect(init.headers['Content-Type']).toBeUndefined();
    }
  });

  test('parallel requests share one refresh, because the cookie rotates', async () => {
    const { client, fetchImpl } = await loggedInClient({
      [ME]: accepts('A2', USER),
      [REFRESH]: () => json(200, { access: 'A2', user: USER }),
    });

    await Promise.all([client.request(ME), client.request(ME), client.request(ME)]);

    expect(calls(fetchImpl, REFRESH)).toHaveLength(1);
  });

  test('an ended session is reported and the request fails', async () => {
    const { client, onChange } = await loggedInClient({
      [ME]: () => json(401, { detail: 'ended' }),
      [REFRESH]: () => json(401, { detail: 'ended' }),
    });

    await expect(client.request(ME)).rejects.toMatchObject({ status: 401 });

    expect(onChange.mock.calls).toEqual([[null]]);
    expect(client.hasAccessToken()).toBe(false);
  });

  test('does not repeat a request when another tab logged in as somebody else', async () => {
    const { client, fetchImpl, onChange } = await loggedInClient({
      '/api/things/': accepts('B1', {}),
      [REFRESH]: () => json(200, { access: 'B1', user: OTHER }),
    });

    await expect(
      client.request('/api/things/', { method: 'POST', body: {} }),
    ).rejects.toMatchObject({ status: 401 });

    expect(calls(fetchImpl, '/api/things/')).toHaveLength(1);
    expect(onChange.mock.calls).toEqual([[OTHER]]);
  });

  test('a server that does not answer is not a logout', async () => {
    const { client, onChange } = await loggedInClient({
      [ME]: () => json(401, { detail: 'expired' }),
      [REFRESH]: () => Promise.reject(new TypeError('network error')),
    });

    await expect(client.request(ME)).rejects.toThrow('network error');

    expect(onChange).not.toHaveBeenCalled();
  });
});

test('logout drops the token only when the server ended the session', async () => {
  let online = false;
  const { client } = await loggedInClient({
    '/api/auth/logout/': () => {
      if (!online) throw new TypeError('network error');
      return json(204);
    },
  });

  await expect(client.logout()).rejects.toThrow('network error');
  expect(client.hasAccessToken()).toBe(true);

  online = true;
  await client.logout();
  expect(client.hasAccessToken()).toBe(false);
});

test('change password uses the new access token from then on', async () => {
  const { client, fetchImpl } = await loggedInClient({
    '/api/auth/change-password/': () => json(200, { access: 'A2', user: USER }),
    [ME]: accepts('A2', USER),
  });

  await client.changePassword('old', 'new');
  await client.request(ME);

  expect(JSON.parse(calls(fetchImpl, '/api/auth/change-password/')[0][1].body)).toEqual({
    current_password: 'old',
    new_password: 'new',
  });
  expect(calls(fetchImpl, ME)).toHaveLength(1);
});

describe('errorMessages', () => {
  test('names the field and leaves out the machine code', () => {
    const error = new ApiError(400, { new_password: ['Too short.'], detail: 'Bad', code: 'x' });

    expect(errorMessages(error)).toEqual(['New password: Too short.', 'Bad']);
  });

  test('has a general message for network errors', () => {
    expect(errorMessages(new TypeError('network error'))).toEqual([
      'Something went wrong. Check your connection and try again.',
    ]);
  });
});

describe('download', () => {
  test('sends Authorization, refreshes on 401 and reads filename', async () => {
    const { client, fetchImpl } = await loggedInClient({
      '/api/reports/issues/?export=csv': (init) =>
        init.headers.Authorization === 'Bearer A2'
          ? new Response('col1\n1\n', {
              status: 200,
              headers: { 'Content-Disposition': 'attachment; filename="issue-report.csv"' },
            })
          : json(401, { detail: 'expired' }),
      [REFRESH]: () => json(200, { access: 'A2', user: USER }),
    });

    const result = await client.download('/api/reports/issues/?export=csv');
    expect(result.filename).toBe('issue-report.csv');
    expect(result.blob).toBeInstanceOf(Blob);
    expect(calls(fetchImpl, REFRESH)).toHaveLength(1);
  });
});
