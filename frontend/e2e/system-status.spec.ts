import { expect, test } from '@playwright/test'

// Phase 1 integration test: browser -> Vite -> Django -> Postgres, Redis, Celery and FastAPI.
test('every service is connected', async ({ page }) => {
  await page.goto('/status')
  await expect(page.getByText('Working', { exact: true })).toHaveCount(5, { timeout: 20_000 })
  await expect(page.getByText(/^Job finished by celery@/)).toBeVisible()
})
