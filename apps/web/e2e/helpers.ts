import { test as base, expect, type Page } from '@playwright/test'

/**
 * Chrome cuts off every request in flight when the machine's network changes, as it does when
 * another project's Docker container stops: on 2026-10-07 two pages stayed blank for 30
 * seconds because their modules were cut off. A page whose document, code or styles were cut
 * off that way is loaded again, up to three times, also when the loading again is cut off;
 * any other failure still fails the test.
 */
export const test = base.extend({
  page: async ({ page }, use) => {
    let reloading = false
    let again = false
    let left = 3
    const reload = () => {
      reloading = true
      again = false
      left -= 1
      page
        .reload()
        .catch(() => {})
        .finally(() => {
          reloading = false
          if (again && left > 0) reload()
        })
    }
    page.on('requestfailed', (request) => {
      const cutOff = request.failure()?.errorText === 'net::ERR_NETWORK_CHANGED'
      const loads = ['document', 'script', 'stylesheet'].includes(request.resourceType())
      if (!cutOff || !loads) return
      if (reloading) again = true
      else if (left > 0) reload()
    })
    await use(page)
  },
})

export { expect }

export const DUMP = 'Call Sita didi tomorrow at 9. Idea: a tea stall app.'

/** A fresh person for each test, so tests never share an account. */
export function newEmail(): string {
  const unique = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`
  return `${test.info().project.name}-${unique}@example.com`
}

/** Through the (fake) WorkOS page and back, signed in as `email`. */
/** Goes to one of the places in the menu: a sidebar on a wide screen, a drawer opened from the
 * Menu button on a narrow one (report 39). */
export async function go(
  page: Page,
  name: 'Chat' | 'Today' | 'Knowledge' | 'Settings',
): Promise<void> {
  const nav = page.getByRole('navigation', { name: 'Main' })
  const link = nav.getByRole('link', { name, exact: true })
  const menu = page.getByRole('button', { name: 'Menu', exact: true })
  const narrow = await menu.isVisible()
  if (narrow && (await menu.getAttribute('aria-expanded')) !== 'true') await menu.click()
  await link.click()
  // Looked for hidden too: on a phone the drawer slides shut and hides its links, and a check
  // late under load found no link at all.
  const picked = page
    .getByRole('navigation', { name: 'Main', includeHidden: true })
    .getByRole('link', { name, exact: true, includeHidden: true })
  await expect(picked).toHaveAttribute('aria-current', 'page')
  // The drawer closes once a place is picked; wait until it has, so the next step starts
  // from a closed one.
  if (narrow) await expect(menu).toHaveAttribute('aria-expanded', 'false')
  if (narrow) await expect(link).toBeHidden()
}

/** Opens Live from the chat's composer, by a tap, as a person does (report 39 section 3.3). */
export async function openLive(page: Page): Promise<void> {
  await go(page, 'Chat')
  await page.getByLabel('Message').fill('')
  await page.getByRole('button', { name: 'Live', exact: true }).click()
}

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
  await expect(next).toBeDisabled()
  await page.getByLabel('I have read who reads what I tell Sakha, and I agree').check()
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
