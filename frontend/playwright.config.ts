import { defineConfig, devices } from '@playwright/test'

// Expects the full stack to be running already: `make dev`.
export default defineConfig({
  testDir: './e2e',
  use: { baseURL: 'http://localhost:5173', trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})
