import { confirmAdult, expect, go, newEmail, onboard, signIn, test } from './helpers'

// Each step's page, kept with the test's results (`test-results/`, cleared at each run).
const shot = (name: string) => test.info().outputPath(name)

// Minimal 1-page valid PDF with "Meeting notes"
const SAMPLE_PDF = Buffer.from(
  '%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n' +
    '3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj\n' +
    '4 0 obj<</Length 44>>stream\nBT /F1 12 Tf 72 712 Td (Meeting notes) Tj ET\nendstream\nendobj\n' +
    '5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n' +
    'xref\n0 6\n0000000000 65535 f \n0000000009 00000 n \n0000000056 00000 n \n0000000111 00000 n \n0000000236 00000 n \n0000000330 00000 n \n' +
    'trailer<</Size 6/Root 1 0 R>>\nstartxref\n405\n%%EOF',
)

async function checkNoSidewaysScroll(page: import('@playwright/test').Page, step: string) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(overflow, `Horizontal overflow of ${overflow}px at step: ${step}`).toBeLessThanOrEqual(0)
}

test('the daily-use journey end to end on desktop', async ({ page }) => {
  // A whole journey takes 15 to 30 s; the default 30 s limit failed it on a busy laptop.
  test.slow()
  const prefix = 'desktop'

  // 1. Sign in
  const email = newEmail()
  await page.goto('/')
  await signIn(page, email)
  await confirmAdult(page)
  await onboard(page, 'Asha')
  await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible()
  await checkNoSidewaysScroll(page, 'sign-in')
  await page.screenshot({
    path: shot(`${prefix}-01-today-morning.png`),
    fullPage: true,
  })

  // 2. Capture a dump & 3. See it sorted on Today
  await page.getByLabel('Capture').fill('Call Sita didi tomorrow at 9. Idea: a tea stall app.')
  await page.getByLabel('Capture').press('Enter')
  const capture = page.getByRole('region', { name: 'Last capture' })
  await expect(capture.getByRole('listitem')).toHaveText([
    'Task Call Sita didi tomorrow at 9',
    'Note a tea stall app',
  ])
  const open = page.getByRole('region', { name: 'Open items' })
  await expect(open.getByText('Call Sita didi tomorrow at 9')).toBeVisible()
  await checkNoSidewaysScroll(page, 'dump-sorted')
  await page.screenshot({ path: shot(`${prefix}-02-dump-sorted.png`), fullPage: true })

  // 4. Chat with a question card and an approval card
  await go(page, 'Chat')
  await expect(page.getByRole('heading', { name: 'Chat' })).toBeVisible()

  // 4a. Question card
  await page.getByLabel('Message').fill('Move my meeting')
  await page.getByLabel('Message').press('Enter')
  const qCard = page.getByRole('region', { name: 'Question: Which meeting' })
  await expect(qCard.getByRole('group', { name: /Which meeting should I move\?/ })).toBeVisible()
  await checkNoSidewaysScroll(page, 'question-card')
  await page.screenshot({
    path: shot(`${prefix}-03-question-card.png`),
    fullPage: true,
  })

  await qCard.getByLabel('The dentist on Tuesday').check()
  await qCard.getByRole('button', { name: 'Answer' }).click()
  const log = page.getByRole('list', { name: 'Conversation' })
  await expect(log.getByText('Done: The dentist on Tuesday.')).toBeVisible()

  // 4b. Approval card
  await page.getByLabel('Message').fill('Forget what you know about Asha')
  await page.getByLabel('Message').press('Enter')
  const aCard = page.getByRole('region', { name: 'Approve forget fact' })
  await expect(aCard.getByRole('button', { name: 'Approve' })).toBeVisible()
  // What the action touches in words, under a label a person reads, never a code name.
  await expect(aCard.getByText('Fact', { exact: true })).toBeVisible()
  await expect(aCard.getByText('fact_id')).toHaveCount(0)
  await checkNoSidewaysScroll(page, 'approval-card')
  await page.screenshot({
    path: shot(`${prefix}-04-approval-card.png`),
    fullPage: true,
  })

  await aCard.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByRole('status')).toHaveText('Done.')
  await expect(aCard).toHaveCount(0)
  await checkNoSidewaysScroll(page, 'approval-decided')
  await page.screenshot({
    path: shot(`${prefix}-05-approval-decided.png`),
    fullPage: true,
  })

  // 5. Upload a PDF
  await go(page, 'Today')
  await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible()
  await page.getByLabel('I wrote this').check()
  await page.getByLabel('Add a file').setInputFiles({
    name: 'notes.pdf',
    mimeType: 'application/pdf',
    buffer: SAMPLE_PDF,
  })
  await expect(page.getByRole('status')).toHaveText(
    'Kept notes.pdf. Sakha is sorting it like anything you say.',
  )
  const files = page.getByRole('region', { name: 'Files' })
  await expect(files.getByRole('link', { name: 'notes.pdf' })).toBeVisible()
  await expect(files.getByText('1 page, yours')).toBeVisible()
  await checkNoSidewaysScroll(page, 'upload-pdf')
  await page.screenshot({ path: shot(`${prefix}-06-pdf-uploaded.png`), fullPage: true })

  // 6. Export
  await go(page, 'Knowledge')
  await expect(page.getByRole('heading', { name: 'What Sakha knows' })).toBeVisible()
  const exportCard = page.getByRole('region', { name: 'Export' })
  await expect(exportCard).toBeVisible()
  await checkNoSidewaysScroll(page, 'export-card')
  await page.screenshot({ path: shot(`${prefix}-07-export.png`), fullPage: true })

  const downloadPromise = page.waitForEvent('download')
  await exportCard.getByRole('link', { name: 'JSON' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBeTruthy()

  // 7. Sign out
  await go(page, 'Settings')
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible()
  await checkNoSidewaysScroll(page, 'settings')
  await page.screenshot({ path: shot(`${prefix}-08-settings.png`), fullPage: true })

  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('status')).toHaveText('You are signed out.')
  await checkNoSidewaysScroll(page, 'signed-out')
  await page.screenshot({ path: shot(`${prefix}-09-signed-out.png`), fullPage: true })

  await page.reload()
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
})

test('the daily-use journey end to end at 400px phone width in dark mode', async ({ page }) => {
  // A whole journey takes 15 to 30 s; the default 30 s limit failed it on a busy laptop.
  test.slow()
  const prefix = 'phone-400px-dark'
  await page.setViewportSize({ width: 400, height: 800 })
  await page.emulateMedia({ colorScheme: 'dark' })

  // 1. Sign in
  const email = newEmail()
  await page.goto('/')
  await signIn(page, email)
  await confirmAdult(page)
  await onboard(page, 'Asha')
  await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible()
  await checkNoSidewaysScroll(page, 'sign-in')
  await page.screenshot({
    path: shot(`${prefix}-01-today-morning.png`),
    fullPage: true,
  })

  // 2. Capture a dump & 3. See it sorted on Today
  await page.getByLabel('Capture').fill('Call Sita didi tomorrow at 9. Idea: a tea stall app.')
  await page.getByLabel('Capture').press('Enter')
  const capture = page.getByRole('region', { name: 'Last capture' })
  await expect(capture.getByRole('listitem')).toHaveText([
    'Task Call Sita didi tomorrow at 9',
    'Note a tea stall app',
  ])
  const open = page.getByRole('region', { name: 'Open items' })
  await expect(open.getByText('Call Sita didi tomorrow at 9')).toBeVisible()
  await checkNoSidewaysScroll(page, 'dump-sorted')
  await page.screenshot({ path: shot(`${prefix}-02-dump-sorted.png`), fullPage: true })

  // 4. Chat with a question card and an approval card
  await go(page, 'Chat')
  await expect(page.getByRole('heading', { name: 'Chat' })).toBeVisible()

  // 4a. Question card
  await page.getByLabel('Message').fill('Move my meeting')
  await page.getByLabel('Message').press('Enter')
  const qCard = page.getByRole('region', { name: 'Question: Which meeting' })
  await expect(qCard.getByRole('group', { name: /Which meeting should I move\?/ })).toBeVisible()
  await checkNoSidewaysScroll(page, 'question-card')
  await page.screenshot({
    path: shot(`${prefix}-03-question-card.png`),
    fullPage: true,
  })

  await qCard.getByLabel('The dentist on Tuesday').check()
  await qCard.getByRole('button', { name: 'Answer' }).click()
  const log = page.getByRole('list', { name: 'Conversation' })
  await expect(log.getByText('Done: The dentist on Tuesday.')).toBeVisible()

  // 4b. Approval card
  await page.getByLabel('Message').fill('Forget what you know about Asha')
  await page.getByLabel('Message').press('Enter')
  const aCard = page.getByRole('region', { name: 'Approve forget fact' })
  await expect(aCard.getByRole('button', { name: 'Approve' })).toBeVisible()
  // What the action touches in words, under a label a person reads, never a code name.
  await expect(aCard.getByText('Fact', { exact: true })).toBeVisible()
  await expect(aCard.getByText('fact_id')).toHaveCount(0)
  await checkNoSidewaysScroll(page, 'approval-card')
  await page.screenshot({
    path: shot(`${prefix}-04-approval-card.png`),
    fullPage: true,
  })

  await aCard.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByRole('status')).toHaveText('Done.')
  await expect(aCard).toHaveCount(0)
  await checkNoSidewaysScroll(page, 'approval-decided')
  await page.screenshot({
    path: shot(`${prefix}-05-approval-decided.png`),
    fullPage: true,
  })

  // 5. Upload a PDF
  await go(page, 'Today')
  await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible()
  await page.getByLabel('I wrote this').check()
  await page.getByLabel('Add a file').setInputFiles({
    name: 'notes.pdf',
    mimeType: 'application/pdf',
    buffer: SAMPLE_PDF,
  })
  await expect(page.getByRole('status')).toHaveText(
    'Kept notes.pdf. Sakha is sorting it like anything you say.',
  )
  const files = page.getByRole('region', { name: 'Files' })
  await expect(files.getByRole('link', { name: 'notes.pdf' })).toBeVisible()
  await expect(files.getByText('1 page, yours')).toBeVisible()
  await checkNoSidewaysScroll(page, 'upload-pdf')
  await page.screenshot({ path: shot(`${prefix}-06-pdf-uploaded.png`), fullPage: true })

  // 6. Export
  await go(page, 'Knowledge')
  await expect(page.getByRole('heading', { name: 'What Sakha knows' })).toBeVisible()
  const exportCard = page.getByRole('region', { name: 'Export' })
  await expect(exportCard).toBeVisible()
  await checkNoSidewaysScroll(page, 'export-card')
  await page.screenshot({ path: shot(`${prefix}-07-export.png`), fullPage: true })

  const downloadPromise = page.waitForEvent('download')
  await exportCard.getByRole('link', { name: 'JSON' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBeTruthy()

  // 7. Sign out
  await go(page, 'Settings')
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible()
  await checkNoSidewaysScroll(page, 'settings')
  await page.screenshot({ path: shot(`${prefix}-08-settings.png`), fullPage: true })

  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('status')).toHaveText('You are signed out.')
  await checkNoSidewaysScroll(page, 'signed-out')
  await page.screenshot({ path: shot(`${prefix}-09-signed-out.png`), fullPage: true })

  await page.reload()
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
})
