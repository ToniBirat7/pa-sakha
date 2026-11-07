import { expect, go, newUser, test } from './helpers'

// The evening's "Did I get these right?" comes with a card of the same facts (#121): a tap
// keeps the chosen ones as true, with no turn, and the rest wait in Memory as before. The
// dump already raised that card (report 53 section 4); the evening raises no second one.
test('a fact tapped on the evening card is kept, the other still waits', async ({ page }) => {
  const email = await newUser(page)
  await page
    .getByLabel('Capture')
    .fill('Maybe: Dai, birthday: Kartik 4. Maybe: Didi, works at: Nepa Wholesale.')
  await page.getByLabel('Capture').press('Enter')
  await expect(page.getByRole('textbox', { name: 'Capture' })).toHaveValue('')
  // The test server's own hook, on the API's port (playwright.config.ts): not proxied.
  const hook = `http://127.0.0.1:8011/e2e/rituals/evening?email=${encodeURIComponent(email)}`
  const ran = await page.request.post(hook)
  expect(ran.ok()).toBe(true)

  await page.reload()
  const needs = page.getByRole('region', { name: 'Needs you' })
  await expect(needs.getByText(/1 question\./)).toBeVisible()
  await expect(needs.getByText(/^I caught these from what you said\./)).toBeVisible()
  await expect(needs.getByText(/^The ones you choose are kept as true\./)).toBeVisible()

  await go(page, 'Chat')
  const card = page.getByRole('region', { name: 'Question: Is this right?' })
  await card.getByLabel('Dai: birthday Kartik 4').check()
  await card.getByRole('button', { name: 'Answer' }).click()
  await expect(card).toHaveCount(0)

  await go(page, 'Knowledge')
  const unsure = page.getByRole('region', { name: 'To confirm' })
  await expect(unsure.getByText('Nepa Wholesale')).toBeVisible()
  await expect(unsure.getByText('Kartik 4')).toHaveCount(0)
  await expect(page.getByText('Kartik 4', { exact: true })).toBeVisible() // kept, in its card
})
