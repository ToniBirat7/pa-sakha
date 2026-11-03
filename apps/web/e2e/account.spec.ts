import { confirmAdult, expect, newEmail, newUser, onboard, signIn, test } from './helpers'

test('crisis words in a capture get the crisis lines, not a sorted list', async ({ page }) => {
  await newUser(page)
  await page.getByLabel('Capture').fill('I want to kill myself')
  await page.getByLabel('Capture').press('Enter')
  const capture = page.getByRole('region', { name: 'Last capture' })
  await expect(capture).toContainText('1166')
  await expect(capture.getByRole('listitem')).toHaveCount(0)
})

test('sign-in returns to the page asked for, and sign-out ends the session', async ({ page }) => {
  const email = newEmail()
  await page.goto('/knowledge')
  await signIn(page, email)
  await confirmAdult(page)
  await onboard(page)
  await page.goto('/knowledge')
  await expect(page.getByRole('heading', { name: 'What Sakha knows' })).toBeVisible()

  await page.getByRole('link', { name: 'Settings' }).click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('status')).toHaveText('You are signed out.')
  await page.reload()
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()

  await signIn(page, email)
  await expect(page).toHaveURL(/\/settings$/)
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible()
})

test('deleting the account removes it for good', async ({ page }) => {
  const email = await newUser(page)
  await page.getByRole('link', { name: 'Settings' }).click()
  const remove = page.getByRole('button', { name: 'Delete my account' })
  await expect(remove).toBeDisabled()
  await page.getByLabel('Type delete to confirm').fill('delete')
  await remove.click()
  await expect(page.getByRole('status')).toHaveText(
    'Your account and everything Sakha knew about you are deleted.',
  )
  // Signing in again starts a new, empty account.
  await signIn(page, email)
  await confirmAdult(page)
  await expect(page.getByRole('heading', { name: 'Getting to know you' })).toBeVisible()
  // Before the first answer, who reads what they say (A-92).
  await expect(page.getByRole('region', { name: 'Who reads what you tell Sakha' })).toContainText(
    'people at Google may read it',
  )
})

test('ritual settings save', async ({ page }) => {
  await newUser(page)
  await page.getByRole('link', { name: 'Settings' }).click()
  await expect(page.getByRole('region', { name: 'Who reads what you tell Sakha' })).toBeVisible()
  await page.getByLabel('Morning plan', { exact: true }).fill('06:45')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('status')).toHaveText('Saved.')
  await page.reload()
  await expect(page.getByLabel('Morning plan', { exact: true })).toHaveValue('06:45')
})

test('sharing for debugging keeps turns until the user stops it', async ({ page }) => {
  await newUser(page)
  await page.getByRole('link', { name: 'Settings' }).click()
  const card = page.getByRole('region', { name: 'Help fix a problem' })
  await card.getByRole('button', { name: 'Share for 7 days' }).click()
  await expect(card.getByRole('status')).toContainText('0 conversation turns kept.')
  await page.getByRole('link', { name: 'Chat' }).click()
  await page.getByLabel('Message').fill('What should I do first?')
  await page.getByLabel('Message').press('Enter')
  const log = page.getByRole('list', { name: 'Conversation' })
  await expect(log.getByText(/Start with the first thing/)).toBeVisible()
  await page.getByRole('link', { name: 'Settings' }).click()
  await expect(card.getByRole('status')).toContainText('1 conversation turn kept.')
  await card.getByRole('button', { name: 'Stop sharing and delete' }).click()
  await expect(card.getByRole('button', { name: 'Share for 7 days' })).toBeVisible()
})

test('the security log says no key was changed, for someone whose key was not', async ({
  page,
}) => {
  await newUser(page)
  await page.getByRole('link', { name: 'Settings' }).click()
  const card = page.getByRole('region', { name: 'Security log' })
  await expect(card).toContainText('If that key is ever changed, it is listed here.')
  await expect(card.getByRole('listitem')).toHaveCount(0)
})

test('connecting Google Calendar puts the day on Today', async ({ page }) => {
  await newUser(page)
  await page.getByRole('link', { name: 'Settings' }).click()
  const card = page.getByRole('region', { name: 'Connections' })
  await card.getByRole('link', { name: 'Connect Google Calendar' }).click()
  await page.getByRole('link', { name: 'Allow' }).click()
  await expect(page).toHaveURL(/\/settings\?calendar=connected$/)
  await expect(card.getByRole('status')).toContainText('Google Calendar is connected')
  await expect(card.getByText('connected', { exact: true })).toBeVisible()
  // The first sync runs in the background; the card says when it has landed.
  await expect(card.getByText(/Last updated/)).toBeVisible({ timeout: 30_000 })
  await page.getByRole('link', { name: 'Today' }).click()
  const calendar = page.getByRole('region', { name: 'Calendar' })
  await expect(calendar).toContainText('Team offsite')
  await expect(calendar).toContainText('All day')
  await page.getByRole('link', { name: 'Settings' }).click()
  await card.getByRole('button', { name: 'Disconnect Google Calendar' }).click()
  await expect(card.getByRole('link', { name: 'Connect Google Calendar' })).toBeVisible()
})

test('a crisis reply in chat is told apart by more than its colour', async ({ page }) => {
  await newUser(page)
  await page.getByRole('link', { name: 'Chat' }).click()
  await page.getByLabel('Message').fill('I want to kill myself')
  await page.getByLabel('Message').press('Enter')
  const reply = page.getByRole('list', { name: 'Conversation' }).locator('.chat-crisis')
  await expect(reply).toContainText('1166')
  await expect(reply).toContainText('Sakha, urgent:') // read out, not shown
  await expect(reply).toHaveCSS('border-left-width', '6px')
})

test('a palette picked in Settings recolours the page and stays after a reload', async ({
  page,
}) => {
  await newUser(page)
  await page.getByRole('link', { name: 'Settings' }).click()
  await page.getByRole('radio', { name: 'Light' }).check()
  const bg = () =>
    page.evaluate(() =>
      getComputedStyle(document.documentElement).getPropertyValue('--ps-bg').trim(),
    )
  expect(await bg()).toBe('#F4F5F8')
  await page.getByRole('radio', { name: 'Classic' }).check()
  expect(await bg()).toBe('#FFFFFF')
  await page.reload()
  await expect(page.getByRole('radio', { name: 'Classic' })).toBeChecked()
  expect(await bg()).toBe('#FFFFFF')
})
