import { expect, type Page } from '@playwright/test'

export const PASSWORD = 'correct-horse-battery'

export const newEmail = () => `e2e-${crypto.randomUUID()}@example.com`

export async function register(page: Page, email = newEmail()) {
  await page.goto('/')
  await page.getByRole('link', { name: 'Get started' }).first().click()
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByText('No projects yet')).toBeVisible()
}

export async function createProject(page: Page, name = 'Bakery') {
  await page.getByLabel('What do you want to build?').fill('A site for my bakery')
  await page.getByLabel('Project name').fill(name)
  await page.getByRole('button', { name: 'Create project' }).click()
  await expect(page.getByRole('heading', { name })).toBeVisible()
}

export async function createFile(page: Page, path: string, text: string) {
  await page.getByRole('button', { name: 'New file' }).click()
  await page.getByLabel('File path').fill(path)
  await page.getByRole('button', { name: 'Create file' }).click()
  await page.getByLabel(`Text of ${path}`).fill(text)
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  // The button is off while it saves, too.
  await expect(page.getByText('Not saved', { exact: true })).toBeHidden()
}
