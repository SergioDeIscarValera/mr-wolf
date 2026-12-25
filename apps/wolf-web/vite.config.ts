/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const api = process.env.WOLF_API ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': new URL('./src', import.meta.url).pathname } },
  // A service worker speaks for the whole site from an address that never changes.
  worker: {
    rolldownOptions: {
      output: { entryFileNames: ({ name }) => (name === 'sw' ? 'sw.js' : 'assets/[name]-[hash].js') },
    },
  },
  server: {
    host: '127.0.0.1',
    // The browser only ever talks to this origin; the API stays behind it.
    proxy: { '/api': { target: api, ws: true, rewrite: (path) => path.replace(/^\/api/, '') } },
  },
  test: { environment: 'jsdom', restoreMocks: true, setupFiles: ['src/testing.ts'] },
})
