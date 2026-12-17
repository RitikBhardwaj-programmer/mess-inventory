import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '../auth/AuthContext.jsx';

// Reads every page of a paged list, in the same shape as one page. When the list changes while
// we read, rows move between pages and one could be missed, so we start again.
async function getAllPages(api, path) {
  const joiner = path.includes('?') ? '&' : '?';
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    const first = await api(path);
    const rows = new Map(first.results.map((row) => [row.id, row]));
    const pageCount = first.results.length ? Math.ceil(first.count / first.results.length) : 1;
    for (let page = 2; page <= pageCount; page += 1) {
      const next = await api(`${path}${joiner}page=${page}`).catch((error) => {
        if (error.status === 404) return null; // The list got shorter: this page is gone.
        throw error;
      });
      if (next?.count !== first.count) break;
      next.results.forEach((row) => rows.set(row.id, row));
    }
    if (rows.size === first.count) return { ...first, results: [...rows.values()] };
  }
  throw new Error('The list changed while it was loading. Try again.');
}

// Loads `path` with the authenticated client. A null path loads nothing.
// Reloading the same path keeps previous data visible; switching to a new path clears it.
// `allPages` is for lists that must be complete; other lists use Pager.
export function useApiGet(path, { allPages = false } = {}) {
  const { api } = useAuth();
  const [version, setVersion] = useState(0);
  const [result, setResult] = useState({ key: null, path: null, data: null, error: null });
  const key = path ? `${version}:${path}` : null;

  useEffect(() => {
    if (!path) return undefined;
    let active = true;
    const requestKey = `${version}:${path}`;
    (allPages ? getAllPages(api, path) : api(path)).then(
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
  }, [allPages, api, path, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const samePath = path !== null && result.path === path;
  return {
    data: samePath ? result.data : null,
    error: samePath ? result.error : null,
    loading: key !== null && result.key !== key,
    reload,
  };
}
