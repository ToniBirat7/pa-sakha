import { createRequire } from 'node:module'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig, devices } from '@playwright/test'

// Real API, Postgres and DBOS behind a fake WorkOS page and a fake model
// (services/api/tests/e2e_server.py), and the real web app in front. Needs the dev database:
// docker compose -f infra/docker-compose.yml up -d
const API_PORT = 8011
const WEB = 'http://localhost:5183'
// Absolute, so Python reads its venv from a plain path (with `../../.venv` it warned that
// sys.prefix was unexpected).
const ROOT = fileURLToPath(new URL('../..', import.meta.url))
// Wherever pnpm put Vite (the workspace is hoisted for Expo).
const VITE = join(
  dirname(createRequire(import.meta.url).resolve('vite/package.json')),
  'bin/vite.js',
)

export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  // Three times Playwright's default: with the laptop busy on other work, a page that was
  // right appeared after five seconds and two tests failed (2026-10-05). A page that is
  // wrong still fails, later.
  expect: { timeout: 15_000 },
  reporter: 'list',
  use: {
    baseURL: WEB,
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    { name: 'phone', use: { ...devices['Pixel 7'] } },
  ],
  webServer: [
    {
      command: `"${join(ROOT, '.venv/bin/python')}" "${join(ROOT, 'services/api/tests/e2e_server.py')}" --port ${API_PORT} --web-origin ${WEB}`,
      url: `http://127.0.0.1:${API_PORT}/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
    {
      // Straight to Vite: a pnpm wrapper puts it in its own process group, which Playwright
      // cannot stop, so the run never ends.
      command: `node "${VITE}" --port 5183 --strictPort`,
      url: WEB,
      env: { PA_SAKHA_API: `http://127.0.0.1:${API_PORT}` },
      reuseExistingServer: !process.env.CI,
    },
  ],
})
