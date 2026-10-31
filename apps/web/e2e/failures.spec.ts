import { DUMP, expect, newUser, test } from './helpers'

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

test('a capture sent again after a lost connection goes under the id it had', async ({ page }) => {
  await newUser(page)
  const ids: string[] = []
  await page.route('**/v1/dumps', async (route) => {
    ids.push(route.request().postDataJSON().id)
    await route.fetch() // it arrives and is stored; only the answer is lost
    await route.abort()
  })
  await page.getByLabel('Capture').fill(DUMP)
  await page.getByLabel('Capture').press('Enter')
  await expect(page.getByRole('alert')).toBeVisible()
  await expect(page.getByLabel('Capture')).toHaveValue(DUMP)
  expect(ids).toHaveLength(2)

  await page.unroute('**/v1/dumps')
  const sent = page.waitForRequest('**/v1/dumps')
  await page.getByLabel('Capture').press('Enter')
  ids.push((await sent).postDataJSON().id)
  expect(new Set(ids).size).toBe(1)
  await expect(page.getByRole('textbox', { name: 'Capture' })).toHaveValue('')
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

test('an approval is decided once, and how it ended is said', async ({ page }) => {
  await newUser(page)
  const card = {
    id: '0199a8c0-0000-7000-8000-000000000001',
    tool: 'add_task',
    args: { title: 'Pay the electricity bill' },
    provenance: { title: 'untrusted' },
    reason: 'from a document you added',
    tainted: true,
    expires_at: '2099-01-01T00:00:00Z',
    names: {},
  }
  let waiting = [card]
  let decided = 0
  let answer: () => void = () => {}
  await page.route('**/v1/approvals', (route) => route.fulfill({ json: waiting }))
  await page.route('**/v1/approvals/*', async (route) => {
    decided += 1
    await new Promise<void>((resolve) => {
      answer = resolve
    })
    waiting = []
    await route.fulfill({ json: { status: 'failed', reason: 'ValueError', result: null } })
  })
  await page.getByRole('link', { name: 'Chat' }).click()
  const approve = page.getByRole('button', { name: 'Approve' })
  await approve.click()
  // While the decision is on its way neither button can decide again.
  await expect(approve).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Reject' })).toBeDisabled()
  await approve.click({ force: true })
  answer()
  // The card goes, and a failed action does not look like one that ran.
  await expect(page.getByRole('status')).toHaveText(
    'Sakha tried and could not do that. Ask again if you still want it.',
  )
  await expect(approve).toHaveCount(0)
  expect(decided).toBe(1)
})

test('Enter that picks a word while composing does not send, and a page says its name', async ({
  page,
}) => {
  await newUser(page)
  await expect(page).toHaveTitle('Today - Sakha')
  await page.getByRole('link', { name: 'Chat' }).click()
  await expect(page).toHaveTitle('Chat - Sakha')
  await expect(page.getByRole('main')).toBeFocused()

  let sent = 0
  await page.route('**/v1/chat/stream', async (route) => {
    sent += 1
    await route.continue()
  })
  const box = page.getByLabel('Message')
  await box.fill('नमस्ते')
  await box.dispatchEvent('keydown', { key: 'Enter', isComposing: true, bubbles: true })
  await expect(box).toHaveValue('नमस्ते')
  expect(sent).toBe(0)
  await box.press('Enter')
  const log = page.getByRole('list', { name: 'Conversation' })
  await expect(log.locator('p[lang="und-Deva"]', { hasText: 'नमस्ते' })).toBeVisible()
  expect(sent).toBe(1)

  // The finished reply is read out once, and what was there on arrival is not.
  const news = page.locator('[data-news]')
  await expect(news).toHaveAttribute('aria-live', 'polite')
  await expect(news).not.toBeEmpty()
  await expect(news).toHaveText(
    await log.getByRole('listitem').last().locator('p').last().innerText(),
  )
  await page.reload()
  await expect(log.getByRole('listitem').first()).toBeVisible()
  await expect(news).toBeEmpty()
})

test('a capture still unsorted after a minute stops saying "Sorting", and is not sent twice', async ({
  page,
}) => {
  await newUser(page)
  await page.clock.install()
  let kept = 0
  const unsorted = async (route: import('@playwright/test').Route) => {
    if (route.request().method() === 'POST') kept += 1
    if (route.request().method() === 'DELETE') return route.continue()
    const answer = await route.fetch()
    await route.fulfill({ json: { ...(await answer.json()), status: 'queued', items: [] } })
  }
  await page.route('**/v1/dumps', unsorted)
  await page.route('**/v1/dumps/*', unsorted)
  await page.getByLabel('Capture').fill(DUMP)
  await page.getByLabel('Capture').press('Enter')
  const last = page.getByRole('region', { name: 'Last capture' })
  await expect(last.getByText('Sorting', { exact: true })).toBeVisible()
  // A minute at once: the watch ends by its deadline, or by a request that ran out of time.
  // Either way the capture is stored, so the box is empty and the card stops promising.
  await page.clock.runFor(62_000)
  await expect(last.getByText('Kept, not sorted yet')).toBeVisible()
  await expect(last.getByText(/Nothing is lost/)).toBeVisible()
  await expect(page.getByRole('textbox', { name: 'Capture' })).toHaveValue('')
  expect(kept).toBe(1)
  // The page may still be asking: a request caught as the test ends is not a failure.
  await page.unrouteAll({ behavior: 'ignoreErrors' })
})

test('a long conversation can be read back past its latest page', async ({ page }) => {
  await newUser(page)
  const said = (n: number) => ({
    id: `0199-${String(n).padStart(4, '0')}`,
    role: n % 2 ? 'user' : 'assistant',
    kind: 'chat',
    at: '2026-10-05T06:00:00Z',
    text: `message ${n}`,
    cited: [],
    citations: [],
    nudge_id: null,
    disclosed: false,
    disclosure: null,
    crisis: false,
  })
  const asked: (string | null)[] = []
  await page.route('**/v1/chat*', async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const before = new URL(route.request().url()).searchParams.get('before')
    asked.push(before)
    const from = before ? 1 : 3
    const count = before ? 2 : 50
    await route.fulfill({ json: Array.from({ length: count }, (_, i) => said(from + i)) })
  })
  await page.getByRole('link', { name: 'Chat' }).click()
  const log = page.getByRole('list', { name: 'Conversation' })
  await expect(log.getByRole('listitem')).toHaveCount(50)
  await expect(log.getByText('message 2', { exact: true })).toHaveCount(0)

  await page.getByRole('button', { name: 'Earlier messages' }).click()
  await expect(log.getByRole('listitem')).toHaveCount(52)
  await expect(log.getByRole('listitem').first()).toContainText('message 1')
  expect(asked.at(-1)).toBe(said(3).id)
  // A short page is the start of the conversation: nothing further back to ask for.
  await expect(page.getByRole('button', { name: 'Earlier messages' })).toHaveCount(0)
  await page.unrouteAll({ behavior: 'ignoreErrors' })
})

test('an action Sakha was refused says why', async ({ page }) => {
  await newUser(page)
  const row = {
    at: '2026-10-05T06:00:00Z',
    tool: 'add_task',
    outcome: 'denied',
    approver: 'user',
    tainted: true,
    args: {},
    reason: 'rejected by you',
  }
  await page.route('**/v1/audit*', (route) => route.fulfill({ json: [row] }))
  await page.getByRole('link', { name: 'Knowledge' }).click()
  const did = page.getByRole('region', { name: 'What Sakha did' })
  await expect(did.getByText('add task')).toBeVisible()
  await expect(did.getByText(/^denied, .+: rejected by you$/)).toBeVisible()
})

test('a second click while a link is being kept does not keep it twice', async ({ page }) => {
  await newUser(page)
  let kept = 0
  let answer: () => void = () => {}
  await page.route('**/v1/links', async (route) => {
    kept += 1
    await new Promise<void>((resolve) => {
      answer = resolve
    })
    await route.continue()
  })
  const link = page.getByLabel('A link to keep')
  const keep = page.getByRole('button', { name: 'Keep the page' })
  await link.fill('https://recipes.example/dal-bhat')
  await keep.click()
  await expect(keep).toBeDisabled()
  await link.press('Enter') // the form can still be sent from the keyboard
  await keep.click({ force: true })
  answer()
  await expect(page.getByRole('status')).toHaveText(
    'Kept the page from recipes.example. Ask about it in Chat.',
  )
  expect(kept).toBe(1)
  await expect(page.getByRole('region', { name: 'Files' }).getByRole('listitem')).toHaveCount(1)
})
