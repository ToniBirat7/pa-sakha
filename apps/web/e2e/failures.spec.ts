import { expect, test } from '@playwright/test'
import { DUMP, newUser } from './helpers'

// What a person sees when a request fails (report 29, track R7). Routes are failed in the
// browser, so the API behind them is the same one the other specs use.

test('a capture that fails keeps its words, and is sent once', async ({ page }) => {
  await newUser(page)
  let asked = 0
  await page.route('**/v1/dumps', async (route) => {
    asked += 1
    await route.fulfill({ status: 503, json: { detail: 'busy' }, headers: { 'retry-after': '5' } })
  })
  await page.getByLabel('Capture').fill(DUMP)
  await page.getByLabel('Capture').press('Enter')
  await expect(page.getByRole('alert')).toHaveText('Sakha is busy. Try again in a moment.')
  await expect(page.getByLabel('Capture')).toHaveValue(DUMP)
  expect(asked).toBe(1) // an error status is an answer: it is not sent again

  await page.unroute('**/v1/dumps')
  await page.getByLabel('Capture').press('Enter')
  await expect(
    page.getByRole('region', { name: 'Last capture' }).getByRole('listitem'),
  ).toHaveCount(2)
  await expect(page.getByRole('textbox', { name: 'Capture' })).toHaveValue('')
})

test('a capture with no connection keeps its words and says so', async ({ page }) => {
  await newUser(page)
  await page.route('**/v1/dumps', (route) => route.abort())
  await page.getByLabel('Capture').fill(DUMP)
  await page.getByLabel('Capture').press('Enter')
  await expect(page.getByRole('alert')).toHaveText(
    'Sakha is unreachable. Check your connection and try again.',
  )
  await expect(page.getByLabel('Capture')).toHaveValue(DUMP)
})

test('a message sent again after a lost connection goes under the id it had', async ({ page }) => {
  await newUser(page)
  await page.getByRole('link', { name: 'Chat' }).click()
  const ids: string[] = []
  await page.route('**/v1/chat/stream', async (route) => {
    ids.push(route.request().postDataJSON().id)
    await route.abort()
  })
  await page.getByLabel('Message').fill('What should I do first?')
  await page.getByLabel('Message').press('Enter')
  await expect(page.getByRole('alert')).toBeVisible()
  await expect(page.getByLabel('Message')).toHaveValue('What should I do first?')
  expect(ids).toHaveLength(2) // no answer at all: tried once more by itself

  await page.unroute('**/v1/chat/stream')
  const sent = page.waitForRequest('**/v1/chat/stream')
  await page.getByLabel('Message').press('Enter')
  ids.push((await sent).postDataJSON().id)
  expect(new Set(ids).size).toBe(1)
  const log = page.getByRole('list', { name: 'Conversation' })
  await expect(log.getByText(/Start with the first thing on your list/)).toBeVisible()
  await expect(log.getByText('What should I do first?')).toHaveCount(1)
})

test('a busy or unreachable API is not shown as signed out or as a new account', async ({
  page,
}) => {
  await newUser(page)
  await page.route('**/v1/me', (route) =>
    route.fulfill({ status: 503, json: { detail: 'busy' }, headers: { 'retry-after': '5' } }),
  )
  await page.reload()
  await expect(page.getByRole('alert')).toContainText('Sakha is busy. Try again in a moment.')
  await expect(page.getByRole('link', { name: 'Sign in' })).toHaveCount(0)

  await page.unroute('**/v1/me')
  await page.route('**/v1/onboarding', (route) => route.abort())
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('alert')).toContainText('Sakha is unreachable.')
  await expect(page.getByRole('heading', { name: 'Getting to know you' })).toHaveCount(0)

  await page.unroute('**/v1/onboarding')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible()
})

test('Today shows what it could load, and asks again for what it could not', async ({ page }) => {
  await newUser(page)
  await page.getByLabel('Capture').fill(DUMP)
  await page.getByLabel('Capture').press('Enter')
  const open = page.getByRole('region', { name: 'Open items' })
  await expect(open.getByText('Call Sita didi tomorrow at 9')).toBeVisible()

  // The calendar and the inbox fail: the open items are still there.
  const broken = (route: import('@playwright/test').Route) =>
    route.fulfill({ status: 500, json: { detail: 'Internal Server Error' } })
  await page.route('**/v1/calendar/today', broken)
  await page.route('**/v1/inbox', broken)
  await page.reload()
  await expect(open.getByText('Call Sita didi tomorrow at 9')).toBeVisible()
  await expect(page.getByRole('alert')).toContainText('Something went wrong. Try again.')

  // The items fail too: it says so, not "Loading" for good, and asking again works.
  await page.route('**/v1/items', broken)
  await page.reload()
  await expect(open.getByText('Not loaded.')).toBeVisible()
  await page.unroute('**/v1/items')
  await page.unroute('**/v1/calendar/today')
  await page.unroute('**/v1/inbox')
  await page.getByRole('button', { name: 'Load again' }).click()
  await expect(open.getByText('Call Sita didi tomorrow at 9')).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
})
