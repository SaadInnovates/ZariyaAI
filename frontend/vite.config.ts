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
    proxy: { '/api': DJANGO, '/admin': DJANGO, '/static/admin': DJANGO },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    restoreMocks: true,
  },
})
