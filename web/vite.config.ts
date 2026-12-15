import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// In development the API runs on port 8000 (python -m fundfit.api); the browser only ever talks
// to one origin, as in production.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  build: { target: 'es2022', sourcemap: false, cssCodeSplit: false },
  test: { environment: 'node', include: ['src/**/*.test.ts'] },
})
