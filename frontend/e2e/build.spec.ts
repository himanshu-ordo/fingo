import { expect, test } from '@playwright/test'
import { createFile, createProject, register } from './helpers.js'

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
    ['css/style.css', 'color: teal'],
    ['js/script.js', 'querySelector'],
  ]) {
    await page.getByRole('button', { name: name.split('/').at(-1), exact: true }).click()
    await expect(page.getByLabel(`Text of ${name}`)).toContainText(text)
  }
  await page.getByRole('button', { name: 'Check files' }).click()
  await expect(page.getByText('No problems found in 3 files.')).toBeVisible({ timeout: 15_000 })
})

// Phase 6 integration test: edit a file, save it, restore an earlier snapshot, ask for a change.
test('a website is edited, taken back and changed by FINGO', async ({ page }) => {
  await register(page)
  await createProject(page)
  await page.getByRole('button', { name: 'Build my website' }).click()
  const text = page.getByLabel('Text of index.html')
  const versions = page.getByRole('region', { name: 'Versions' })
  await page.getByRole('button', { name: 'index.html' }).click({ timeout: 20_000 })
  await expect(versions).toContainText('the same as in version 1')

  // Edit by hand. Nothing else may happen to the files until this is saved.
  await text.click()
  await page.keyboard.press('ControlOrMeta+A')
  await page.keyboard.type('<html><h1>Mine</h1></html>')
  await expect(versions).toContainText('Save your open changes first')
  await expect(page.getByRole('button', { name: 'Go back' })).toHaveCount(0)
  await page.keyboard.press('ControlOrMeta+S')
  await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeDisabled()
  await expect(versions).toContainText('in no version yet')

  // Take it back.
  await page.getByRole('button', { name: 'Go back' }).click()
  const dialog = page.getByRole('dialog', { name: 'Go back to version 1?' })
  await expect(dialog).toContainText('Changes index.html.')
  await dialog.getByRole('button', { name: 'Go back' }).click()
  await expect(text).toContainText('A site for my bakery')
  await expect(versions).toContainText('Before you went back')

  // Let FINGO change it, then undo that.
  await page.getByLabel('What should FINGO change?').fill('Add opening hours')
  await page.getByRole('button', { name: 'Change my website' }).click()
  await expect(page.getByRole('heading', { name: 'FINGO is changing your website' })).toBeVisible()
  await expect(text).toContainText('<p>Add opening hours</p>', { timeout: 20_000 })
  await expect(text).toContainText('A site for my bakery')
  await page.getByRole('button', { name: 'Undo this change' }).click()
  await expect(text).not.toContainText('Add opening hours')
  await expect(versions).toContainText('the same as in version 1')

  await page.reload()
  await page.getByRole('button', { name: 'index.html' }).click()
  await expect(text).toContainText('A site for my bakery')
  await expect(versions.getByRole('listitem')).toHaveCount(3)
})

test('the keyboard can leave the editor', async ({ page }) => {
  await register(page)
  await createProject(page)
  await createFile(page, 'a.txt', 'one')
  await page.getByLabel('Text of a.txt').click()
  await page.keyboard.press('Home')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeEnabled()
  await page.keyboard.press('Escape')
  await page.keyboard.press('Tab')
  await expect(page.getByLabel('Text of a.txt')).not.toBeFocused()
})
