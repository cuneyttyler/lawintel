import { defineConfig, devices } from '@playwright/test'

// Browser tests run against their own backend (port 5011, database
// `lawintel_e2e`, rebuilt from the sample data on every run) and their own
// Vite server (port 5191), so they never touch the development database or
// collide with `make dev`. PostgreSQL must be up: `make services`.
const BACKEND_PORT = 5011
const FRONTEND_PORT = 5191

const python =
  process.env.E2E_PYTHON ?? (process.platform === 'win32' ? 'venv\\Scripts\\python.exe' : 'python')

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  // The first request after the backend starts pays for its cold start.
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://localhost:${FRONTEND_PORT}`,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: `${python} scripts/e2e_server.py ${BACKEND_PORT}`,
      cwd: '../backend',
      url: `http://127.0.0.1:${BACKEND_PORT}/api/v1/health/`,
      // Creating and migrating the database dominates; container storage on a
      // developer machine can make that take minutes.
      timeout: 600_000,
      reuseExistingServer: !!process.env.E2E_REUSE_SERVERS,
    },
    {
      command: `npx vite --port ${FRONTEND_PORT} --strictPort`,
      url: `http://localhost:${FRONTEND_PORT}`,
      env: { VITE_API_BASE_URL: `http://127.0.0.1:${BACKEND_PORT}/api/v1` },
      timeout: 60_000,
      reuseExistingServer: !!process.env.E2E_REUSE_SERVERS,
    },
  ],
})
