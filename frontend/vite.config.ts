/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Dev: the React app talks only to Django's /api/v1 (ARCHITECTURE §2). The dev server proxies /api and /admin to
// Django, so no CORS is needed; production serves both from one origin behind Caddy (Sprint 7).
// 127.0.0.1, not localhost: localhost can resolve to IPv6 first on Windows and hang.
const DJANGO = process.env.ZARIYA_DJANGO_URL ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // '/admin/' with the slash: '/admin' alone also caught the React page /admin-overview (404 on reload)
    // changeOrigin: lets ZARIYA_DJANGO_URL point at the deployed API (its Django accepts only its own Host header)
    proxy: Object.fromEntries(['/api', '/admin/', '/static/admin'].map((p) => [p, { target: DJANGO, changeOrigin: true }])),
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    restoreMocks: true,
    // the whole app renders per test; 5 s was flaky on the 7 GB dev machine while the servers run
    testTimeout: 15_000,
  },
})
