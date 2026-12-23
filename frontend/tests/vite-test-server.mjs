import { createServer } from 'vite';

// Keep developer .env files and inherited VITE_* values out of every SSR test.
export function createTestServer(apiBase = 'http://127.0.0.1:8081') {
  return createServer({
    appType: 'custom',
    logLevel: 'silent',
    envFile: false,
    define: { 'import.meta.env.VITE_APP_API_BASE_URL': JSON.stringify(apiBase) },
    server: { middlewareMode: true, hmr: false },
  });
}
