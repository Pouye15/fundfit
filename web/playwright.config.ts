import { defineConfig, devices } from '@playwright/test'

const port = 8766
const livePort = 8767 // scripted fake models, no network: see scripts/e2e_fake_server.py

// The tests drive the production build served by the Python API (the same thing that ships).
export default defineConfig({
  testDir: 'e2e',
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  use: { baseURL: `http://127.0.0.1:${port}`, trace: 'off' },
  projects: [
    { name: 'desktop', testIgnore: /live\.spec/, use: { ...devices['Desktop Chrome'] } },
    { name: 'live-scripted', testMatch: /live\.spec/, use: { ...devices['Desktop Chrome'], baseURL: `http://127.0.0.1:${livePort}` } },
    { name: 'phone-360', testIgnore: /live\.spec|keyboard/, use: { ...devices['Pixel 5'], viewport: { width: 360, height: 740 } } },
  ],
  webServer: [
    {
      command: '../.venv/bin/python -m fundfit.api',
      cwd: '.',
      env: { PORT: String(port), FUNDFIT_WEB_DIR: 'dist', PYTHONPATH: '..' },
      url: `http://127.0.0.1:${port}/api/health`,
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: `../.venv/bin/python ../scripts/e2e_fake_server.py ${livePort}`,
      cwd: '.',
      url: `http://127.0.0.1:${livePort}/api/health`,
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
})
