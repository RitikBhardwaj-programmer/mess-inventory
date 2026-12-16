import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { createAuthClient } from './authClient.js';

const AuthContext = createContext(null);

const ANONYMOUS = { status: 'anonymous', user: null };

export const ROLES = {
  ADMIN: { label: 'Admin', home: '/admin' },
  STORE_MANAGER: { label: 'Store Manager', home: '/store' },
  MESS_MANAGER: { label: 'Mess Manager', home: '/mess' },
};

// `client` is injectable for tests; the app uses one real client.
export function AuthProvider({ client: givenClient, children }) {
  const [client] = useState(() => givenClient ?? createAuthClient());
  const [state, setState] = useState({ status: 'loading', user: null });

  useEffect(() => {
    let active = true;
    const show = (user) => setState(user ? { status: 'authenticated', user } : ANONYMOUS);
    client.setSessionChangeHandler(show);
    // Silent login: if the refresh cookie is still valid, this restores the session
    // after a page reload without asking for the password again.
    client
      .refresh()
      .then((user) => {
        if (active) show(user);
      })
      .catch(() => {
        if (active) setState(ANONYMOUS);
      });
    return () => {
      active = false;
    };
  }, [client]);

  const login = useCallback(
    async (email, password) => {
      const user = await client.login(email, password);
      setState({ status: 'authenticated', user });
      return user;
    },
    [client],
  );

  const logout = useCallback(async () => {
    await client.logout();
    setState(ANONYMOUS);
  }, [client]);

  const changePassword = useCallback(
    async (currentPassword, newPassword) => {
      const user = await client.changePassword(currentPassword, newPassword);
      setState({ status: 'authenticated', user });
      return user;
    },
    [client],
  );

  const value = useMemo(
    () => ({
      ...state,
      login,
      logout,
      changePassword,
      api: client.request,
      download: client.download,
    }),
    [state, login, logout, changePassword, client],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside <AuthProvider>.');
  return value;
}
