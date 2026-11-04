import { DUMP, expect, go, newUser, test } from './helpers'

// #87 acceptance: a new user signs in, confirms 18+, dumps, sees sorted items, chats and
// deletes a memory, all in the browser.
test('the text core loop, from sign-in to forgetting', async ({ page }) => {
  await newUser(page)
  await expect(page.getByRole('region', { name: 'Morning plan' })).toBeVisible()

  await page.getByLabel('Capture').fill(DUMP)
  await page.getByLabel('Capture').press('Enter')
  const capture = page.getByRole('region', { name: 'Last capture' })
  await expect(capture.getByRole('listitem')).toHaveText([
    'Task Call Sita didi tomorrow at 9',
    'Note a tea stall app',
  ])
  const open = page.getByRole('region', { name: 'Open items' })
  await expect(open.getByText('Call Sita didi tomorrow at 9')).toBeVisible()
  await open.getByRole('button', { name: 'Done: Call Sita didi tomorrow at 9' }).click()
  await expect(open.getByText('Call Sita didi tomorrow at 9')).toHaveCount(0)

  await go(page, 'Chat')
  await page.getByLabel('Message').fill('What should I do first?')
  await page.getByLabel('Message').press('Enter')
  const log = page.getByRole('list', { name: 'Conversation' })
  await expect(log.getByText('What should I do first?')).toBeVisible()
  await expect(log.getByText(/Start with the first thing on your list/)).toBeVisible()
  await expect(page.getByText('Sakha is an AI assistant, not a person.')).toBeVisible()
  // Each message says when it was sent (report 29, C9).
  await expect(log.locator('time').first()).toHaveAttribute('datetime', /^\d{4}-\d\d-\d\dT/)

  await go(page, 'Knowledge')
  await expect(page.getByRole('heading', { name: 'What Sakha knows' })).toBeVisible()
  // The coverage map (ADR 0029): what was told, and what Sakha does not look at.
  const seen = page.getByRole('region', { name: 'What Sakha can see' })
  await expect(seen.getByText('Not connected. I know only the dates you tell me.')).toBeVisible()
  await expect(seen.getByText(/1 goal\./)).toBeVisible()
  await expect(seen.getByText(/I do not read WhatsApp, Viber, Messenger, SMS/)).toBeVisible()
  await expect(page.getByText('Asha', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Why Name' }).click()
  await expect(page.getByRole('region', { name: 'Why Sakha knows this' })).toContainText(
    'Name: Asha',
  )
  await page.getByRole('button', { name: 'Delete Name' }).click()
  await page.getByRole('button', { name: 'Yes, delete Name' }).click()
  await expect(page.getByRole('status')).toHaveText('Deleted. Sakha no longer knows that.')
  await expect(page.getByText('Asha', { exact: true })).toHaveCount(0)
  await expect(page.getByRole('region', { name: 'Why Sakha knows this' })).toHaveCount(0)
  await page.reload()
  await expect(page.getByRole('heading', { name: 'What Sakha knows' })).toBeVisible()
  await expect(page.getByText('Asha', { exact: true })).toHaveCount(0)
})

test('a memory can be corrected, and a capture deleted with what came from it', async ({
  page,
}) => {
  await newUser(page)
  await page.getByLabel('Capture').fill(DUMP)
  await page.getByLabel('Capture').press('Enter')
  const capture = page.getByRole('region', { name: 'Last capture' })
  await expect(capture.getByRole('listitem')).toHaveCount(2)
  await capture.getByRole('button', { name: 'Delete what I said' }).click()
  await capture.getByRole('button', { name: 'Yes, delete what I said' }).click()
  await expect(page.getByRole('status')).toHaveText(
    'Deleted what you said, with 2 items and 0 memories from it.',
  )
  await expect(
    page.getByRole('region', { name: 'Open items' }).getByText('Call Sita didi'),
  ).toHaveCount(0)

  await go(page, 'Knowledge')
  await page.getByRole('button', { name: 'Correct Goal this month' }).click()
  await page.getByRole('textbox', { name: 'Correct Goal this month' }).fill('Ship the pilot')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Ship the pilot', { exact: true })).toBeVisible()
  await expect(page.getByText('Finish the grant report', { exact: true })).toHaveCount(0)
})

test('compiled pages show what Sakha knows, and a delete leaves them at once', async ({ page }) => {
  await newUser(page)
  await go(page, 'Knowledge')
  const pages = page.getByRole('region', { name: 'Your pages' })
  await pages.getByText('core.md', { exact: true }).click()
  await expect(pages.getByText(/- name: Asha/)).toBeVisible()
  await page.getByRole('button', { name: 'Delete Name' }).click()
  await page.getByRole('button', { name: 'Yes, delete Name' }).click()
  await expect(page.getByRole('status')).toHaveText('Deleted. Sakha no longer knows that.')
  // The page stays open while it is rebuilt without the deleted fact.
  await expect(pages.getByText(/goal this month: Finish the grant report/)).toBeVisible()
  await expect(pages.getByText(/name: Asha/)).toHaveCount(0)
})

// ADR 0028: an unclear request becomes a card with answers to pick from, and the pick is the
// person's next message.
test('an unclear request is asked as a card, and the answer picked is acted on', async ({
  page,
}) => {
  // 18 to 30 s on this laptop; the default 30 s limit failed it when the laptop was busy.
  test.slow()
  await newUser(page)
  await go(page, 'Chat')
  await page.getByLabel('Message').fill('Move my meeting to Friday')
  await page.getByLabel('Message').press('Enter')
  const card = page.getByRole('region', { name: 'Question: Which meeting' })
  await expect(card.getByRole('group', { name: /Which meeting should I move\?/ })).toBeVisible()
  const answer = card.getByRole('button', { name: 'Answer' })
  await expect(answer).toBeDisabled()
  await card.getByLabel('Something else', { exact: true }).check()
  await expect(answer).toBeDisabled() // nothing written yet
  await card.getByLabel('The review with Prakash').check()
  await answer.click()
  const log = page.getByRole('list', { name: 'Conversation' })
  await expect(log.getByText('Done: The review with Prakash.')).toBeVisible()
  await expect(card).toHaveCount(0)

  // Today says what waits for the person, and leads to it.
  await page.getByLabel('Message').fill('Move my meeting, please')
  await page.getByLabel('Message').press('Enter')
  await expect(card).toBeVisible()
  await go(page, 'Today')
  const needs = page.getByRole('region', { name: 'Needs you' })
  await expect(needs.getByText(/1 question\./)).toBeVisible()
  await needs.getByRole('link', { name: 'Answer in Chat' }).click()
  await card.getByLabel('The dentist on Tuesday').check()
  await card.getByRole('button', { name: 'Answer' }).click()
  await expect(log.getByText('Done: The dentist on Tuesday.')).toBeVisible()
  await go(page, 'Today')
  await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible()
  await expect(needs).toHaveCount(0)
  await go(page, 'Chat')

  // In their own words, and a card can be skipped.
  await page.getByLabel('Message').fill('Move my meeting again')
  await page.getByLabel('Message').press('Enter')
  await card.getByLabel('Something else', { exact: true }).check()
  await card.getByLabel(/^Something else: /).fill('The call with Aama')
  await card.getByLabel(/^Something else: /).press('Enter')
  await expect(log.getByText('Done: The call with Aama.')).toBeVisible()
  await page.getByLabel('Message').fill('Move my meeting once more')
  await page.getByLabel('Message').press('Enter')
  await card.getByRole('button', { name: 'Skip' }).click()
  await expect(card).toHaveCount(0)
  await expect(log.getByText(/^Done: /)).toHaveCount(3)
})

test('a message held while every model is busy is answered on the page later', async ({ page }) => {
  await newUser(page)
  await go(page, 'Chat')
  // Unique per run: the fake model is busy for a few seconds per message text.
  await page.getByLabel('Message').fill(`What now, ${Date.now()}? (all models busy)`)
  await page.getByLabel('Message').press('Enter')
  const log = page.getByRole('list', { name: 'Conversation' })
  await expect(log.getByText(/Sakha is busy right now/)).toBeVisible()
  // No reload: the page looks again while the API retries.
  await expect(log.getByText('Answered later')).toBeVisible({ timeout: 30_000 })
  await expect(log.getByText(/Sorry for the wait/)).toBeVisible()
})

test('a reply shows while it is being written', async ({ page }) => {
  await newUser(page)
  await go(page, 'Chat')
  await page.getByLabel('Message').fill('What should I do first? (slowly)')
  await page.getByLabel('Message').press('Enter')
  const log = page.getByRole('list', { name: 'Conversation' })
  // The person's own message at once, then the reply as far as the model has written it.
  await expect(log.getByText('What should I do first? (slowly)')).toBeVisible()
  await expect(page.getByLabel('Message')).toHaveValue('')
  await expect(
    log.getByText('Start with the first thing on your list;', { exact: true }),
  ).toBeVisible()
  await expect(log.getByText(/I will keep the rest in mind\.$/)).toBeVisible()
  // The stored conversation has replaced both: the morning greeting, the message, the reply.
  await expect(log.getByRole('listitem')).toHaveCount(3)
  // The turn is over and nothing is typed: the composer offers Live again.
  await expect(page.getByRole('button', { name: 'Live', exact: true })).toBeVisible()
})

test('a link is kept as the page a visitor reads', async ({ page }) => {
  await newUser(page)
  const link = page.getByLabel('A link to keep')
  const keep = page.getByRole('button', { name: 'Keep the page' })
  await expect(keep).toBeDisabled()
  await link.fill('https://nowhere.example/')
  await keep.click()
  await expect(page.getByRole('alert')).toHaveText(
    'Sakha could not keep that link: that address was not found.',
  )
  await link.fill('https://recipes.example/dal-bhat')
  await link.press('Enter')
  await expect(page.getByRole('status')).toHaveText(
    'Kept the page from recipes.example. Ask about it in Chat.',
  )
  await expect(link).toHaveValue('')
  const files = page.getByRole('region', { name: 'Files' })
  await expect(
    files.getByRole('link', { name: 'Dal bhat - https://recipes.example/dal-bhat' }),
  ).toBeVisible()
  // The planted line was hidden on the page, so it was left out and counted.
  await expect(
    files.getByText('1 page, from someone else, 49 hidden characters left out'),
  ).toBeVisible()
})

test('a file is kept, listed, and deleted', async ({ page }) => {
  await newUser(page)
  await page.getByLabel('I wrote this').check()
  await page.getByLabel('Add a file').setInputFiles({
    name: 'plan.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('Idea: a podcast about local food.'),
  })
  await expect(page.getByRole('status')).toHaveText(
    'Kept plan.txt. Sakha is sorting it like anything you say.',
  )
  const files = page.getByRole('region', { name: 'Files' })
  await expect(files.getByRole('link', { name: 'plan.txt' })).toBeVisible()
  await expect(files.getByText('1 page, yours')).toBeVisible()
  await expect(
    page.getByRole('region', { name: 'Open items' }).getByText('a podcast about local food'),
  ).toBeVisible()
  await files.getByRole('button', { name: 'Delete plan.txt' }).click()
  await files.getByRole('button', { name: 'Yes, delete plan.txt' }).click()
  await expect(page.getByRole('status')).toHaveText('Deleted plan.txt.')
  await expect(page.getByRole('region', { name: 'Files' })).toHaveCount(0)
})
