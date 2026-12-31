import { expect, test } from '@playwright/test'
import { createFile, createProject, register } from './helpers.js'

// Phase 4 integration test: Django submits a background job and the user sees its final status.
test('checking files finds a problem, and finds none once it is fixed', async ({ page }) => {
  await register(page)
  await createProject(page)
  await createFile(page, 'index.html', '<h1>Bread</h1>\n<link rel="stylesheet" href="style.css">')
  await page.getByRole('button', { name: 'Check files' }).click()
  await expect(page.getByText('1 problem found.')).toBeVisible({ timeout: 15_000 })
  await expect(page.getByText('index.html, line 2:')).toBeVisible()
  await expect(page.getByText('style.css does not exist.')).toBeVisible()

  await createFile(page, 'style.css', 'h1 { color: teal }')
  await page.getByRole('button', { name: 'Check files' }).click()
  await expect(page.getByText('No problems found in 2 files.')).toBeVisible({ timeout: 15_000 })
})
