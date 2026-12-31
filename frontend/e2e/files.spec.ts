import { expect, test } from '@playwright/test'
import { createFile, createProject, register } from './helpers.js'

// Phase 3 integration test: a user can create a project and persist multiple files.
test('files are created, changed, renamed, deleted and kept', async ({ page }) => {
  await register(page)
  await createProject(page)
  await createFile(page, 'index.html', '<h1>Fresh bread</h1>')
  await createFile(page, 'css/site.css', 'h1 { color: teal }')

  await page.reload()
  await page.getByRole('button', { name: 'index.html' }).click()
  await expect(page.getByLabel('Text of index.html')).toHaveText('<h1>Fresh bread</h1>')
  await page.getByRole('button', { name: 'site.css' }).click()
  await expect(page.getByLabel('Text of css/site.css')).toHaveText('h1 { color: teal }')

  await page.getByRole('button', { name: 'New file' }).click()
  await page.getByLabel('File path').fill('../secret.txt')
  await page.getByRole('button', { name: 'Create file' }).click()
  await expect(page.getByText(/Use only letters/)).toBeVisible()
  await page.getByRole('button', { name: 'Cancel' }).click()

  await page.getByRole('button', { name: 'Rename' }).click()
  await page.getByLabel('New path').fill('css/main.css')
  await page.getByRole('button', { name: 'Rename' }).click()
  await expect(page.getByRole('button', { name: 'main.css' })).toBeVisible()

  await page.getByRole('button', { name: 'Delete file' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete file' }).click()
  await expect(page.getByRole('button', { name: 'main.css' })).toBeHidden()
  await expect(page.getByRole('button', { name: 'index.html' })).toBeVisible()
})

test('two tabs cannot silently overwrite each other', async ({ page, context }) => {
  await register(page)
  await createProject(page)
  await createFile(page, 'index.html', 'one')
  await createFile(page, 'other.html', 'x')
  await page.getByRole('button', { name: 'index.html' }).click()
  await page.getByLabel('Text of index.html').fill('mine')

  const tab = await context.newPage()
  await tab.goto(page.url())
  await tab.getByRole('button', { name: 'index.html' }).click()
  await tab.getByLabel('Text of index.html').fill('theirs')
  await tab.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(tab.getByText('Not saved', { exact: true })).toBeHidden()

  // Unsaved text survives a look at another file, and still counts as based on the old version.
  await page.getByRole('button', { name: 'other.html' }).click()
  await expect(page.getByLabel('Text of other.html')).toBeVisible()
  await page.getByRole('button', { name: 'index.html' }).click()
  await expect(page.getByLabel('Text of index.html')).toHaveText('mine')
  await expect(page.getByRole('alert')).toContainText('changed somewhere else')
  await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeDisabled()
  await page.getByRole('button', { name: 'Save mine over it' }).click()
  await expect(page.getByRole('alert')).toBeHidden()

  // The other tab is the one that is behind now. Here the API is what notices.
  await tab.getByLabel('Text of index.html').fill('theirs again')
  await tab.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(tab.getByRole('alert')).toContainText('changed somewhere else')
  await tab.getByRole('button', { name: 'Drop mine' }).click()
  await expect(tab.getByLabel('Text of index.html')).toHaveText('mine')
  await expect(tab.getByRole('alert')).toBeHidden()
})

// Uses the development bucket in Supabase, so it needs `make storage` first.
test('an uploaded image is stored and shown', async ({ page }) => {
  await register(page)
  await createProject(page)
  const png =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
  await page.getByLabel('Upload files').setInputFiles([
    { name: 'My Logo.png', mimeType: 'image/png', buffer: Buffer.from(png, 'base64') },
    { name: 'fake.png', mimeType: 'image/png', buffer: Buffer.from('not an image') },
  ])
  await expect(page.getByRole('alert')).toContainText('fake.png: This is not a real .png file.')
  await page.getByRole('button', { name: 'My-Logo.png' }).click()
  const image = page.getByRole('img', { name: 'images/My-Logo.png' })
  await expect(image).toBeVisible()
  expect(await image.evaluate((node: HTMLImageElement) => node.decode().then(() => node.naturalWidth))).toBe(1)
  await page.getByRole('button', { name: 'Delete project' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete project' }).click()
  await expect(page.getByText('No projects yet')).toBeVisible()
})
