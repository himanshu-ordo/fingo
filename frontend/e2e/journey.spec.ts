import { expect, test } from '@playwright/test'
import { newEmail, PASSWORD, register } from './helpers.js'

// Phase 10 integration test: the complete user journey works, and nobody else can take part in it.
test('from a sentence to a finished website', async ({ page, browser, baseURL }) => {
  test.setTimeout(120_000)
  const email = newEmail()
  await register(page, email)
  const prompt = page.getByLabel('What do you want to build?')
  await prompt.fill('Build me a site for my bakery')
  await prompt.press('Enter')
  await expect(page.getByRole('heading', { name: 'Site for my bakery' })).toBeVisible()
  const address = page.url()

  await page.getByRole('button', { name: 'Build my website' }).click()
  const heading = page.frameLocator('iframe[title="Preview of your website"]').getByRole('heading')
  await expect(heading).toBeVisible({ timeout: 30_000 })
  await page.getByLabel('What should FINGO change?').fill('Say hello in a friendlier way')
  await page.getByRole('button', { name: 'Change my website' }).click()
  await expect(page.getByRole('button', { name: 'Undo this change' })).toBeVisible({ timeout: 30_000 })

  const report = page.getByRole('region', { name: 'Test' })
  await report.getByRole('button', { name: 'Test my website' }).click()
  await expect(report.getByRole('heading', { name: 'Your website works' })).toBeVisible({ timeout: 60_000 })

  const waiting = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download ZIP' }).click()
  expect((await waiting).suggestedFilename()).toBe('site-for-my-bakery.zip')

  // Someone else sees none of it.
  const other = await (await browser.newContext({ baseURL })).newPage()
  await other.goto(address)
  await expect(other.getByRole('heading', { name: 'Log in' })).toBeVisible()
  await register(other)
  await other.goto(address)
  await expect(other.getByRole('heading', { name: 'This project does not exist' })).toBeVisible()

  // It is still there after signing out and in again.
  await page.getByRole('button', { name: 'Log out' }).click()
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Log in' }).click()
  await expect(page).toHaveURL(address)
  await expect(heading).toBeVisible({ timeout: 30_000 })
})
