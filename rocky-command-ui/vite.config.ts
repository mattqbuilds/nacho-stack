import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    host: '127.0.0.1',
    proxy: {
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
    },
  },
  preview: { port: 4173, host: '127.0.0.1' },
})