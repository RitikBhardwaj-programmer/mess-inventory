import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  // React Fast Refresh in dev and the automatic JSX runtime (files need no `import React`).
  plugins: [react()],
  server: {
    port: 5173,
    // The browser talks only to Vite; /api is forwarded to Django, so no CORS is needed.
    // Django runs on 8800 because Windows often reserves the ranges around 8000.
    proxy: { '/api': 'http://127.0.0.1:8800' },
  },
  test: {
    environment: 'jsdom',
  },
});
