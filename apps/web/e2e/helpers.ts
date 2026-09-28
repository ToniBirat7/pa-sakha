import { expect, type Page, test } from '@playwright/test'

export const DUMP = 'Call Sita didi tomorrow at 9. Idea: a tea stall app.'

/** A fresh person for each test, so tests never share an account. */
export function newEmail(): string {
  const unique = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`
  return `${test.info().project.name}-${unique}@example.com`
}

/** Through the (fake) WorkOS page and back, signed in as `email`. */
export async function signIn(page: Page, email: string): Promise<void> {
  await page.getByRole('link', { name: 'Sign in' }).click()
  await page.getByLabel('Email').fill(email)
  await page.getByRole('button', { name: 'Continue' }).click()
}

export async function confirmAdult(page: Page): Promise<void> {
  await expect(page.getByRole('heading', { name: 'Before we start' })).toBeVisible()
  const next = page.getByRole('button', { name: 'Continue' })
  await expect(next).toBeDisabled()
  await page.getByLabel('I am 18 or older').check()
  await next.click()
}

export async function onboard(page: Page, name = 'Asha'): Promise<void> {
  await expect(page.getByRole('heading', { name: 'Getting to know you' })).toBeVisible()
  await page.getByLabel('What should I call you?').fill(name)
  await page.getByLabel(/one to three things/).fill('Finish the grant report')
  await page.getByLabel(/Who do you plan around/).fill('Sita, sister')
  await page.getByRole('button', { name: 'Make my first plan' }).click()
  await expect(page.getByRole('heading', { name: 'You are set up' })).toBeVisible()
  await page.getByRole('button', { name: "See today's plan" }).click()
}

/** A new user, signed in, 18+ confirmed and onboarded, on Today. */
export async function newUser(page: Page): Promise<string> {
  const email = newEmail()
  await page.goto('/')
  await signIn(page, email)
  await confirmAdult(page)
  await onboard(page)
  await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible()
  return email
}
