import { defineConfig, devices } from '@playwright/test'

// Expects the full stack to be running already: `make dev`, or `make rehearsal` for the production image.
const baseURL = process.env.E2E_URL ?? 'http://localhost:5173'

export default defineConfig({
  testDir: './e2e',
  // The rehearsal shares this machine with two containers that are as small as the real ones.
  ...(process.env.E2E_URL ? { workers: 2, expect: { timeout: 15_000 }, timeout: 90_000 } : {}),
  use: {
    baseURL,
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})
