import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '../auth/AuthContext.jsx';

// Loads `path` with the authenticated client. A null path loads nothing.
// While a new path or a reload is loading, the previous data stays visible.
export function useApiGet(path) {
  const { api } = useAuth();
  const [version, setVersion] = useState(0);
  const [result, setResult] = useState({ key: null, data: null, error: null });
  const key = path ? `${version}:${path}` : null;

  useEffect(() => {
    if (!path) return undefined;
    let active = true;
    const requestKey = `${version}:${path}`;
    api(path).then(
      (data) => active && setResult({ key: requestKey, data, error: null }),
      (error) => active && setResult((old) => ({ key: requestKey, data: old.data, error })),
    );
    return () => {
      active = false;
    };
  }, [api, path, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return {
    data: result.data,
    error: result.error,
    loading: key !== null && result.key !== key,
    reload,
  };
}
