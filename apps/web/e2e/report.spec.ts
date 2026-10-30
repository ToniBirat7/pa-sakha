import { expect, newUser, test } from './helpers'

test('a reply can be reported, listed in Settings, and withdrawn', async ({ page }) => {
  await newUser(page)
  await page.getByRole('link', { name: 'Chat' }).click()
  await page.getByLabel('Message').fill('What should I do first?')
  await page.getByLabel('Message').press('Enter')
  const log = page.getByRole('list', { name: 'Conversation' })
  const reply = log.locator('.chat-sakha').last()
  await expect(reply.getByText(/Start with the first thing/)).toBeVisible()
  await expect(log.locator('.chat-user').getByRole('button', { name: /Report/ })).toHaveCount(0)
  await reply.getByRole('button', { name: /Report Sakha reply/ }).click()
  const sheet = page.getByRole('dialog', { name: 'Report this reply' })
  await expect(sheet.getByText(/this one reply and your note, nothing else/)).toBeVisible()
  await expect(sheet.getByText('0/500 characters')).toBeVisible()
  await expect(sheet.getByRole('button', { name: 'Send report' })).toBeDisabled()
  await sheet.getByRole('button', { name: 'Cancel' }).click()
  await expect(sheet).toHaveCount(0)
  await reply.getByRole('button', { name: /Report Sakha reply/ }).click()
  await sheet.getByLabel('Wrong', { exact: true }).check()
  await sheet.getByLabel('Note (optional)').fill('The date is wrong.')
  await sheet.getByRole('button', { name: 'Send report' }).click()
  await expect(page.getByRole('status')).toHaveText('Reported.')
  await expect(reply.getByText('Reported')).toBeVisible()

  await page.getByRole('link', { name: 'Settings' }).click()
  const card = page.getByRole('region', { name: 'Help fix a problem' })
  const reports = card.getByRole('region', { name: 'Your reports' })
  await expect(reports.getByText(/Wrong - /)).toBeVisible()
  await reports.getByRole('button', { name: /Withdraw Wrong/ }).click()
  await expect(reports).toHaveCount(0)
})

test('an already reported reply is shown and a failed send keeps the note', async ({ page }) => {
  await newUser(page)
  await page.getByRole('link', { name: 'Chat' }).click()
  await page.getByLabel('Message').fill('What should I do first?')
  await page.getByLabel('Message').press('Enter')
  const reply = page.getByRole('list', { name: 'Conversation' }).locator('.chat-sakha').last()
  await expect(reply.getByText(/Start with the first thing/)).toBeVisible()
  await reply.getByRole('button', { name: /Report Sakha reply/ }).click()
  const sheet = page.getByRole('dialog', { name: 'Report this reply' })
  await sheet.getByLabel('Other', { exact: true }).check()
  await sheet.getByLabel('Note (optional)').fill('Please check this.')

  await page.route('**/v1/chat/*/report', async (route) => {
    await route.fulfill({
      status: 404,
      contentType: 'application/json',
      body: '{"detail":"reply not found"}',
    })
  })
  await sheet.getByRole('button', { name: 'Send report' }).click()
  await expect(sheet.getByRole('alert')).toHaveText('Reply not found.')
  await expect(sheet.getByLabel('Note (optional)')).toHaveValue('Please check this.')
  await page.unroute('**/v1/chat/*/report')

  const messages = (await (await page.request.get('/v1/chat')).json()) as {
    id: string
    role: string
  }[]
  const messageId = messages.findLast((message) => message.role !== 'user')?.id
  expect(messageId).toBeTruthy()
  const sent = await page.request.post(`/v1/chat/${messageId}/report`, {
    data: { reason: 'other' },
    headers: { 'X-Pa-Sakha-Csrf': '1' },
  })
  expect(sent.status()).toBe(201)
  await sheet.getByRole('button', { name: 'Send report' }).click()
  await expect(page.getByRole('status')).toHaveText('This reply was already reported.')
  await expect(reply.getByText('Reported')).toBeVisible()
})
