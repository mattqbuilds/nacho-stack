import { defineConfig } from 'vite'
import type { ProxyOptions } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

/**
 * Local-only proxies — the UI never talks to external networks (Phase D §2).
 * Shared by dev server (:5173) and preview server (:4173) so the production
 * build used by the perf/E2E/screenshot gates reaches the same backends.
 */
const localProxy: Record<string, ProxyOptions> = {
  // Local Strata LLM server (OpenAI-compatible) — same-origin for the browser.
  '/llm': {
    target: 'http://127.0.0.1:8080',
    changeOrigin: true,
    rewrite: (p) => p.replace(/^\/llm/, ''),
  },
  // Rocky XTTS voice server (rocky_say.py --server, returns audio/wav).
  '/tts': {
    target: 'http://127.0.0.1:59720',
    changeOrigin: true,
    rewrite: (p) => p.replace(/^\/tts/, ''),
  },
  // rocky-ops bridge (FastAPI :8420) — Phase D: /ops/api/snapshot → /api/snapshot.
  '/ops': {
    target: 'http://127.0.0.1:8420',
    changeOrigin: true,
    rewrite: (p) => p.replace(/^\/ops/, ''),
  },
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    host: '127.0.0.1',
    proxy: localProxy,
  },
  preview: {
    port: 4173,
    host: '127.0.0.1',
    proxy: localProxy,
  },
})