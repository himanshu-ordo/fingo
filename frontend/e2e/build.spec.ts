import { expect, test } from '@playwright/test'
import { createProject, register } from './helpers.js'

// Phase 5 integration test: a user enters a prompt and FINGO generates HTML, CSS and JavaScript.
// Needs AI_PROVIDER=mock, so that it is free, quick and always the same: `AI_PROVIDER=mock make dev`.
test('FINGO builds a website from a goal', async ({ page }) => {
  await register(page)
  await createProject(page)
  await page.getByRole('button', { name: 'Build my website' }).click()
  await expect(page.getByRole('heading', { name: 'FINGO is building your website' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'New file' })).toBeDisabled()

  await page.reload() // The build goes on, and the page finds it again.
  await expect(page.getByRole('button', { name: 'index.html' })).toBeVisible({ timeout: 20_000 })
  await expect(page.getByRole('button', { name: 'Build my website' })).toHaveCount(0)
  for (const [name, text] of [
    ['index.html', '<h1>A site for my bakery</h1>'],
    ['style.css', 'color: teal'],
    ['script.js', 'querySelector'],
  ]) {
    await page.getByRole('button', { name }).click()
    await expect(page.getByRole('textbox')).toHaveValue(new RegExp(text))
  }
  await page.getByRole('button', { name: 'Check files' }).click()
  await expect(page.getByText('No problems found in 3 files.')).toBeVisible({ timeout: 15_000 })
})
