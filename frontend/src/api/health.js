// The API answers 503 with the same shape when the database is down, so that is a result too.
export async function getHealth({ signal } = {}) {
  const response = await fetch('/api/health/', { signal });
  if (!response.ok && response.status !== 503) {
    throw new Error(`Health check failed with HTTP ${response.status}`);
  }
  return response.json();
}
