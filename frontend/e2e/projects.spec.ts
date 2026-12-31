import { expect, test, type Page } from '@playwright/test'

const PASSWORD = 'correct-horse-battery'

async function register(page: Page, email: string) {
  await page.goto('/')
  await page.getByRole('link', { name: 'Get started' }).first().click()
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByText('No projects yet')).toBeVisible()
}

const newEmail = () => `e2e-${crypto.randomUUID()}@example.com`

// Phase 2 integration test: a registered user can create and manage their own projects.
test('register, create a project, sign out and in, delete it', async ({ page, browser }) => {
  const email = newEmail()
  await register(page, email)

  await page.getByRole('button', { name: 'Create project' }).click()
  await expect(page.getByText('Describe what you want to build.')).toBeVisible()
  await expect(page.getByText('Give the project a name.')).toBeVisible()

  await page.getByLabel('What do you want to build?').fill('A site for my bakery')
  await page.getByLabel('Project name').fill('Bakery')
  await page.getByRole('button', { name: 'Create project' }).click()
  await expect(page.getByRole('heading', { name: 'Bakery' })).toBeVisible()
  const address = page.url()

  // Somebody else cannot open it.
  const other = await (await browser.newContext()).newPage()
  await register(other, newEmail())
  await other.goto(address)
  await expect(other.getByRole('heading', { name: 'This project does not exist' })).toBeVisible()

  await page.getByRole('button', { name: 'Log out' }).click()
  await expect(page.getByRole('heading', { name: 'Log in' })).toBeVisible()
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill('wrong')
  await page.getByRole('button', { name: 'Log in' }).click()
  await expect(page.getByRole('alert')).toContainText('do not match')
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Log in' }).click()

  await expect(page.getByRole('heading', { name: 'Bakery' })).toBeVisible()
  await page.getByRole('button', { name: 'Delete project' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete project' }).click()
  await expect(page.getByText('No projects yet')).toBeVisible()
})
