import { useEffect, useState } from 'react';
import { getHealth } from '../api/health.js';
import PageFrame from '../components/PageFrame.jsx';

export default function Home() {
  const [health, setHealth] = useState({ status: 'checking...', database: 'checking...' });

  useEffect(() => {
    const controller = new AbortController();
    getHealth({ signal: controller.signal })
      .then(setHealth)
      .catch(() => {
        if (!controller.signal.aborted) {
          setHealth({ status: 'unreachable', database: 'unknown' });
        }
      });
    return () => controller.abort();
  }, []);

  return (
    <PageFrame>
      <h1>Mess Inventory</h1>
      <p>Food stock from the vendor to the central store and the hostel messes.</p>
      <p>
        API status: <strong>{health.status}</strong>
      </p>
      <p>
        Database: <strong>{health.database}</strong>
      </p>
    </PageFrame>
  );
}
