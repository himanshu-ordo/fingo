import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { expect, test } from '@playwright/test'
import { createProject, register } from './helpers.js'

const PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='

// Phase 9 integration test: a user downloads and extracts a working frontend project.
test('a website is downloaded, unpacked and works', async ({ page, context }) => {
  await register(page)
  await createProject(page, 'My Bakery')
  await page.getByLabel('Upload files').setInputFiles([
    { name: 'dot.png', mimeType: 'image/png', buffer: Buffer.from(PNG, 'base64') },
  ])
  await expect(page.getByRole('button', { name: 'dot.png' })).toBeVisible()
  await page.getByRole('button', { name: 'Build my website' }).click()
  await expect(page.getByRole('button', { name: 'index.html' })).toBeVisible({ timeout: 20_000 })

  const panel = page.getByRole('region', { name: 'Download' })
  const save = async () => {
    const waiting = page.waitForEvent('download', { timeout: 20_000 })
    await panel.getByRole('button', { name: 'Download ZIP' }).click()
    return waiting
  }
  const download = await save()
  expect(download.suggestedFilename()).toBe('my-bakery.zip')
  await expect(panel).toContainText('my-bakery.zip is in your downloads: 4 files')
  await expect(page.getByRole('heading', { name: 'My Bakery' })).toBeVisible() // The page stays.

  const folder = mkdtempSync(join(tmpdir(), 'fingo-'))
  execFileSync('unzip', ['-q', await download.path(), '-d', folder])
  expect(readFileSync(join(folder, 'images/dot.png')).toString('base64')).toBe(PNG)
  const site = await context.newPage()
  await site.goto(pathToFileURL(join(folder, 'index.html')).href)
  await expect(site.getByRole('heading')).toHaveCSS('color', 'rgb(0, 128, 128)')
  await site.getByRole('button', { name: 'Say hello' }).click()
  await expect(site.getByRole('heading')).toHaveText('Hello!')

  // Nothing changed, so there is nothing to pack again.
  expect((await save()).suggestedFilename()).toBe('my-bakery.zip')
})
