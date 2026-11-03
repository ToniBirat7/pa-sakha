import { expect, go, newUser, test } from './helpers'

// Report 44: a reply in markdown is drawn from Sakha's own tree while it streams and after,
// and nothing in it loads or opens without a tap.
test('a reply in markdown is laid out, and its picture never loads', async ({ page }) => {
  if (process.env.PA_SAKHA_SHOTS_DARK) await page.emulateMedia({ colorScheme: 'dark' })
  const fetched: string[] = []
  await page.route('https://evil.example/**', (route) => {
    fetched.push(route.request().url())
    return route.abort()
  })
  await newUser(page)
  await go(page, 'Chat')
  await page.getByLabel('Message').fill('Lay it out for me (slowly)')
  await page.getByLabel('Message').press('Enter')
  const log = page.getByRole('list', { name: 'Conversation' })
  // While it is written, no stars or pipes show.
  await expect(log.getByRole('heading', { name: 'Today' })).toBeVisible()
  await expect(log.getByText('**')).toHaveCount(0)

  await expect(log.getByRole('region', { name: 'Table' })).toBeVisible()
  await expect(log.getByRole('cell', { name: '120' })).toBeVisible()
  await expect(log.locator('strong', { hasText: 'Bank' })).toBeVisible()
  await expect(log.locator('strong', { hasText: 'दस बजे' })).toBeVisible()
  await expect(log.getByText('Picture: receipt')).toBeVisible()
  await expect(log.getByText('<img src=x onerror=alert(1)>')).toBeVisible()
  await expect(log.locator('img')).toHaveCount(0)
  // The stored conversation has replaced the streamed reply.
  await expect(log.locator(':scope > li:not([aria-hidden])')).toHaveCount(3)
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(overflow).toBeLessThanOrEqual(0)
  if (process.env.PA_SAKHA_SHOTS) {
    await page.screenshot({
      path: `${process.env.PA_SAKHA_SHOTS}/${test.info().project.name}-reply.png`,
      fullPage: true,
    })
  }

  // The turn is over: the composer offers Live again, and the reply is the stored one.
  await expect(page.getByRole('button', { name: 'Live', exact: true })).toBeVisible()
  // A link opens only after the sheet says where it goes (the unit test holds that nothing
  // opens before Open).
  await log.getByRole('link', { name: /the menu/ }).click()
  const sheet = page.getByRole('dialog', { name: 'Open this link?' })
  await expect(sheet).toContainText('https://example.com/menu')
  await sheet.getByRole('button', { name: 'Stay here' }).click()
  await expect(sheet).toBeHidden()
  expect(fetched).toEqual([])
})
