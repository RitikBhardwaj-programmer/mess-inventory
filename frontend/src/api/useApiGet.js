import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '../auth/AuthContext.jsx';

// Loads `path` with the authenticated client. A null path loads nothing.
// Reloading the same path keeps previous data visible; switching to a new path clears it.
export function useApiGet(path) {
  const { api } = useAuth();
  const [version, setVersion] = useState(0);
  const [result, setResult] = useState({ key: null, path: null, data: null, error: null });
  const key = path ? `${version}:${path}` : null;

  useEffect(() => {
    if (!path) return undefined;
    let active = true;
    const requestKey = `${version}:${path}`;
    api(path).then(
      (data) => active && setResult({ key: requestKey, path, data, error: null }),
      (error) =>
        active &&
        setResult((old) => ({
          key: requestKey,
          path,
          data: old.path === path ? old.data : null,
          error,
        })),
    );
    return () => {
      active = false;
    };
  }, [api, path, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const samePath = path !== null && result.path === path;
  return {
    data: samePath ? result.data : null,
    error: samePath ? result.error : null,
    loading: key !== null && result.key !== key,
    reload,
  };
}
