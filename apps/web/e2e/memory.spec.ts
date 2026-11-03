import { expect, newUser, test } from './helpers'

// What Sakha read and is not sure of waits on the memory page (A-61, A-62): a health fact is
// kept only from a step that shows it in full, and a value against one the person told sits
// beside the value it would replace.
test('a health fact is kept from its own step, and a value against a told one waits beside it', async ({
  page,
}) => {
  await newUser(page)
  await page
    .getByLabel('Capture')
    .fill('Fact: Ama, health: knee problem. Fact: me, goal this month: Win the hackathon.')
  await page.getByLabel('Capture').press('Enter')
  await expect(page.getByRole('textbox', { name: 'Capture' })).toHaveValue('')

  await page.getByRole('navigation').getByRole('link', { name: 'Knowledge' }).click()
  await expect(page.getByRole('region', { name: 'What Sakha knows about you' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Days you told Sakha about' })).toContainText(
    'No days kept yet.',
  )
  const unsure = page.getByRole('region', { name: 'To confirm' })
  await expect(unsure.getByText('knee problem')).toBeVisible()
  await unsure.getByRole('button', { name: 'Confirm Ama, health' }).click()
  await expect(unsure.getByText('Keep this as true?')).toBeVisible()
  await unsure.getByRole('button', { name: 'Keep this' }).click()
  await expect(page.getByRole('status')).toHaveText('Confirmed.')

  await expect(unsure.getByText('Instead of: Finish the grant report')).toBeVisible()
  await expect(unsure.getByRole('button', { name: 'Confirm you, goal this month' })).toHaveText(
    'Keep new',
  )
  await unsure.getByRole('button', { name: 'Keep Finish the grant report' }).click()
  await expect(page.getByRole('status')).toHaveText('Kept Finish the grant report.')
  await expect(unsure).toHaveCount(0)
  await expect(page.getByText('Win the hackathon')).toHaveCount(0)
  await expect(page.getByText('Finish the grant report', { exact: true })).toBeVisible()
})

// "Not now" (A-60): a card leaves Today's list until it comes back, and stays in Memory.
test('a card put off leaves Today and stays in Memory', async ({ page }) => {
  await newUser(page)
  await page.getByLabel('Capture').fill('Fact: Dai, health: a bad back.')
  await page.getByLabel('Capture').press('Enter')
  await expect(page.getByRole('textbox', { name: 'Capture' })).toHaveValue('')
  await page.reload()

  const needs = page.getByRole('region', { name: 'Needs you' })
  await expect(needs.getByText('Dai, health: a bad back')).toBeVisible()
  await expect(needs.getByText(/^Confirmed, Sakha holds it as true\./)).toBeVisible()
  await needs.getByRole('button', { name: 'Not now: Dai, health: a bad back' }).click()
  await expect(page.getByRole('status')).toHaveText(/^Put off\. It comes back \w+day /)
  await expect(needs).toHaveCount(0)

  await page.getByRole('navigation').getByRole('link', { name: 'Knowledge' }).click()
  const unsure = page.getByRole('region', { name: 'To confirm' })
  await expect(unsure.getByText('a bad back')).toBeVisible()
})
