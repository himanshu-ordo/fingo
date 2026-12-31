import { expect, test } from '@playwright/test'
import { createFile, createProject, register } from './helpers.js'

// Phase 8 integration test: a user can run automated tests and view a meaningful testing report.
test('a test finds what is wrong, and a report shows it is fixed', async ({ page }) => {
  test.setTimeout(90_000)
  await register(page)
  await createProject(page)
  await createFile(
    page,
    'index.html',
    '<html><head><title>Bakery</title><meta name="viewport" content="width=device-width"></head>\n' +
      '<body><h1>Bread</h1><link rel="stylesheet" href="style.css"><script src="app.js"></script>\n' +
      '<button onclick="order(this)">Order</button></body></html>',
  )
  await createFile(page, 'app.js', 'function order(button) {\n  basket.add(1)\n}')
  const report = page.getByRole('region', { name: 'Test' })
  await report.getByRole('button', { name: 'Test my website' }).click()
  await expect(report.getByRole('heading', { name: '2 problems found' })).toBeVisible({ timeout: 40_000 })
  await expect(report).toContainText('index.html, line 2: style.css does not exist.')
  await expect(report).toContainText('app.js, line 2: After pressing “Order”: ReferenceError: basket is not defined')
  await expect(report.getByText('Opened 1 page and pressed 2 buttons.')).toBeVisible()
  for (const size of ['computer', 'phone']) {
    const picture = report.getByRole('img', { name: `index.html on a ${size}` })
    await picture.scrollIntoViewIfNeeded()
    await expect.poll(() => picture.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0)
  }

  await createFile(page, 'style.css', 'h1 { color: teal }')
  await expect(report).toContainText('You have changed the website since this test.')
  await page.getByRole('button', { name: 'app.js' }).click()
  await page.getByLabel('Text of app.js').fill('function order(button) { button.textContent = "Ordered" }')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeDisabled()
  await report.getByRole('button', { name: 'Test again' }).click()
  await page.reload() // It goes on without the page.
  await expect(report.getByRole('heading', { name: 'Your website works' })).toBeVisible({ timeout: 40_000 })
})
