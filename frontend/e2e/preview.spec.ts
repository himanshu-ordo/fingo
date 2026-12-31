import { expect, test, type Page } from '@playwright/test'
import { createFile, createProject, register } from './helpers.js'

const preview = (page: Page) => page.frameLocator('iframe[title="Preview of your website"]')
const pageName = (page: Page) => page.getByLabel('Page', { exact: true })

// Phase 7 integration test: a user generates a website, opens the preview and sees it working.
test('a generated website is shown and works', async ({ page }) => {
  await register(page)
  await createProject(page)
  await page.getByRole('button', { name: 'Build my website' }).click()
  const heading = preview(page).getByRole('heading')
  await expect(heading).toHaveText('A site for my bakery', { timeout: 20_000 })
  await expect(heading).toHaveCSS('color', 'rgb(0, 128, 128)')
  await preview(page).getByRole('button', { name: 'Say hello' }).click()
  await expect(heading).toHaveText('Hello!')

  // It follows changes.
  await page.getByRole('button', { name: 'style.css' }).click()
  await page.getByLabel('Text of css/style.css').fill('h1 { color: rgb(1, 2, 3) }')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(heading).toHaveCSS('color', 'rgb(1, 2, 3)')
  await expect(heading).toHaveText('A site for my bakery')
})

test('the website inside cannot reach FINGO', async ({ page }) => {
  await register(page)
  await createProject(page)
  const script = `
    const tries = {
      parent: () => parent.document.title,
      top: () => { if (top === window) return 'alone'; top.location.href = 'about:blank' },
      cookie: () => document.cookie || 'none',
      frame: () => { if (origin !== 'null') return 'has an origin'; throw 0 },
      session: async () => (await fetch('${new URL(page.url()).origin}/api/v1/auth/session', { credentials: 'include' })).text(),
      internal: async () => (await fetch('/internal/v1/ping')).text(),
      worker: async () => { await navigator.serviceWorker.register('/frame.js') },
    }
    for (const [name, attempt] of Object.entries(tries)) {
      Promise.resolve().then(attempt).then((got) => got ?? 'worked', () => 'blocked')
        .then((got) => { document.querySelector('#' + name).textContent = got })
    }`
  const ids = ['parent', 'top', 'cookie', 'frame', 'session', 'internal', 'worker']
  await createFile(page, 'index.html',
    `<html><body>${ids.map((id) => `<p id="${id}"></p>`).join('')}<script>${script}</script></body></html>`)
  for (const id of ids) {
    const expected = id === 'cookie' ? 'none' : 'blocked'
    await expect(preview(page).locator(`#${id}`), id).toHaveText(expected)
  }
  // The same when it is opened on its own, without the frame's rules.
  const address = await page.getByRole('link', { name: 'Open in new tab' }).getAttribute('href')
  expect(new URL(address!).host).not.toBe(new URL(page.url()).host)
  const alone = await page.context().newPage()
  await alone.goto(address!)
  await expect(alone.locator('#frame')).toHaveText('blocked')
  await expect(alone.locator('#session')).toHaveText('blocked')
  await expect(page.getByRole('heading', { name: 'Bakery' })).toBeVisible()
})

test('pages, storage and mistakes', async ({ page }) => {
  await register(page)
  await createProject(page)
  await createFile(page, 'index.html', '<html><body><h1>Home</h1><a href="/about.html">About</a><script>\n' +
    'localStorage.setItem("name", "Ada"); localStorage.visits = 1\nnotThere()\n</script></body></html>')
  await expect(page.getByText('The website reported a problem:')).toBeVisible()
  await expect(page.getByText('index.html, line 3:')).toBeVisible()
  await createFile(page, 'about.html', '<html><body><h1></h1><script type="module" src="about.js"></script></body></html>')
  await createFile(page, 'about.js',
    'document.querySelector("h1").textContent = localStorage.getItem("name") + localStorage.visits + localStorage.length')
  await preview(page).getByRole('link', { name: 'About' }).click()
  await expect(preview(page).getByRole('heading')).toHaveText('Ada12')
  await expect(pageName(page)).toHaveText('about.html')

  // A change keeps the page that is open. Deleting that page goes back to the start.
  await createFile(page, 'about2.txt', 'x')
  await expect(preview(page).getByRole('heading')).toHaveText('Ada12')
  await page.getByRole('button', { name: 'about.html' }).click()
  await expect(page.getByLabel('Text of about.html')).toBeVisible()
  await page.getByRole('button', { name: 'Delete file' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete file' }).click()
  await expect(preview(page).getByRole('heading')).toHaveText('Home')
  await expect(pageName(page)).toHaveText('index.html')
})

test('a preview that is down can be tried again', async ({ page }) => {
  await register(page)
  await createProject(page)
  await page.route('**/preview', (route) => route.fulfill({
    status: 503, json: { error: { code: 'service_unavailable', message: 'The preview does not work right now.', details: null } },
  }))
  await createFile(page, 'index.html', '<html><h1>Home</h1></html>')
  await expect(page.getByRole('alert')).toHaveText('The preview does not work right now.')
  await page.unroute('**/preview')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(preview(page).getByRole('heading')).toHaveText('Home')
  await expect(page.getByRole('alert')).toHaveCount(0)
})

test('a slow image does not hide the website', async ({ page }) => {
  await page.route('https://slow.example/**', () => {}) // Never answers.
  await register(page)
  await createProject(page, 'Bakery')
  await createFile(page, 'index.html', '<html><body><h1>Fresh bread</h1><img src="https://slow.example/a.png"></body></html>')
  await expect(preview(page).getByRole('heading', { name: 'Fresh bread' })).toBeVisible()
  await expect(page.getByText('Loading the preview…')).toBeHidden()
})
