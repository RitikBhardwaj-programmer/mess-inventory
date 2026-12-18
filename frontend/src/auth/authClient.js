// Talks to /api/auth/ and keeps the access token in memory only (never in localStorage).
// The refresh token is an httpOnly cookie the browser sends to /api/auth/; this code
// cannot read it, it can only ask the server to use it. Adapted from College Helpdesk.

// Login, refresh and logout require this header (the backend's CSRF guard).
const CSRF_HEADER = { 'X-Requested-With': 'XMLHttpRequest' };

export class ApiError extends Error {
  constructor(status, data) {
    super(data?.detail || `Request failed with HTTP ${status}`);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

async function readBody(response) {
  if (response.status === 204) return null;
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return null; // Not our API, for example an HTML error page of a proxy.
  }
}

function jsonInit(method, body, extraHeaders = {}) {
  const headers = { Accept: 'application/json', ...extraHeaders };
  const init = { method, headers, credentials: 'same-origin' };
  if (body instanceof FormData) {
    init.body = body; // A file upload: the browser sets the multipart Content-Type itself.
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  return init;
}

export function createAuthClient({ fetchImpl = (...args) => fetch(...args) } = {}) {
  let accessToken = null;
  let userId = null; // Whose token it is.
  let refreshing = null;
  let onSessionChange = null;

  function startSession({ access, user }) {
    accessToken = access;
    userId = user.id;
    return user;
  }

  function endSession() {
    accessToken = null;
    userId = null;
  }

  async function send(path, init) {
    const response = await fetchImpl(path, init);
    const data = await readBody(response);
    if (!response.ok) throw new ApiError(response.status, data);
    return data;
  }

  function withAccessToken(init) {
    if (!accessToken) return init;
    return { ...init, headers: { ...init.headers, Authorization: `Bearer ${accessToken}` } };
  }

  async function login(email, password) {
    return startSession(
      await send('/api/auth/login/', jsonInit('POST', { email, password }, CSRF_HEADER)),
    );
  }

  // Resolves to the user, or null when there is no valid session (401/403). Throws when the
  // server does not answer, because the session may then still be valid.
  // Calls made while a refresh is running share it: the server rotates the cookie on
  // every refresh, so a second parallel refresh would send an already-used token.
  function refresh() {
    if (!refreshing) {
      refreshing = send('/api/auth/refresh/', jsonInit('POST', undefined, CSRF_HEADER))
        .then(startSession)
        .catch((error) => {
          if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
            endSession();
            return null;
          }
          throw error;
        })
        .finally(() => {
          refreshing = null;
        });
    }
    return refreshing;
  }

  // Throws if the server was not reached: the cookie is then still valid, so the page must
  // not tell the user that they are logged out.
  async function logout() {
    await send('/api/auth/logout/', jsonInit('POST', undefined, CSRF_HEADER));
    endSession();
  }

  // Authenticated API call with a JSON body. On 401 it refreshes once through the cookie and
  // retries once. The cookie is shared by all tabs, so another tab may have logged in as
  // somebody else: then the page gets the new user, and the old user's request is not sent
  // again under the new name.
  async function request(path, { method = 'GET', body } = {}) {
    const init = jsonInit(method, body);
    const attempt = () => fetchImpl(path, withAccessToken(init));
    const senderId = userId;
    let response = await attempt();
    if (response.status === 401) {
      const user = await refresh();
      if (onSessionChange) onSessionChange(user);
      if (user && user.id === senderId) response = await attempt();
    }
    const data = await readBody(response);
    if (!response.ok) throw new ApiError(response.status, data);
    return data;
  }

  // Authenticated file download (CSV, Excel, PDF) with the same 401 refresh retry as `request()`.
  async function download(path) {
    const attempt = () =>
      fetchImpl(path, withAccessToken({ method: 'GET', credentials: 'same-origin' }));
    const senderId = userId;
    let response = await attempt();
    if (response.status === 401) {
      const user = await refresh();
      if (onSessionChange) onSessionChange(user);
      if (user && user.id === senderId) response = await attempt();
    }
    if (!response.ok) {
      const data = await readBody(response);
      throw new ApiError(response.status, data);
    }
    const blob = await response.blob();
    const header = response.headers?.get?.('Content-Disposition') || '';
    const match = /filename="([^"]+)"/.exec(header);
    return { blob, filename: match ? match[1] : 'report' };
  }

  // The server ends every old session, this one too, and answers with a new one.
  async function changePassword(currentPassword, newPassword) {
    return startSession(
      await request('/api/auth/change-password/', {
        method: 'POST',
        body: { current_password: currentPassword, new_password: newPassword },
      }),
    );
  }

  return {
    login,
    refresh,
    logout,
    request,
    download,
    changePassword,
    hasAccessToken: () => accessToken !== null,
    // Called with the user, or null, when a request had to refresh the session.
    setSessionChangeHandler(handler) {
      onSessionChange = handler;
    },
  };
}

// Longest email the API accepts (Django's EmailField default on accounts.User.email).
export const EMAIL_MAX_LENGTH = 254;

// `new_password` -> `New password`
function fieldLabel(field) {
  const words = field.replaceAll('_', ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
}

// Flattens a DRF error body ({detail} or {field: [messages]}) into readable lines.
export function errorMessages(error) {
  if (!(error instanceof ApiError) || !error.data || typeof error.data !== 'object') {
    return ['Something went wrong. Check your connection and try again.'];
  }
  return Object.entries(error.data).flatMap(([field, value]) => {
    if (field === 'code') return [];
    const messages = Array.isArray(value) ? value : [String(value)];
    return field === 'detail' || field === 'non_field_errors'
      ? messages
      : messages.map((message) => `${fieldLabel(field)}: ${message}`);
  });
}
