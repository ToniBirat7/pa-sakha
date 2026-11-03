import { colors } from '@pa-sakha/ui'
import type { Page } from '@playwright/test'
import { DUMP, expect, go, newUser, test } from './helpers'

const PAGES = ['Today', 'Chat', 'Knowledge', 'Settings'] as const

function rgb(hex: string): string {
  const [r, g, b] = [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16))
  return `rgb(${r}, ${g}, ${b})`
}

const background = (page: Page) =>
  page.evaluate(() => getComputedStyle(document.body).backgroundColor)

test('no page scrolls sideways, at any width', async ({ page }) => {
  // PA_SAKHA_SHOTS=<dir> saves each page; PA_SAKHA_SHOTS_DARK=1 does it in the dark theme.
  if (process.env.PA_SAKHA_SHOTS_DARK) await page.emulateMedia({ colorScheme: 'dark' })
  await newUser(page)
  await page.getByLabel('Capture').fill(DUMP)
  await page.getByLabel('Capture').press('Enter')
  await expect(page.getByRole('region', { name: 'Last capture' })).toContainText('Call Sita')
  for (const name of PAGES) {
    await go(page, name)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    expect(overflow, `${name} overflows by ${overflow}px`).toBeLessThanOrEqual(0)
    if (process.env.PA_SAKHA_SHOTS) {
      const shot = `${process.env.PA_SAKHA_SHOTS}/${test.info().project.name}-${name}.png`
      await page.screenshot({ path: shot, fullPage: true })
    }
  }
})

test('dark mode follows the device, and the choice in settings wins', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await newUser(page)
  expect(await background(page)).toBe(rgb(colors.dark.bg))
  await go(page, 'Settings')
  await page.getByLabel('Light').check()
  expect(await background(page)).toBe(rgb(colors.light.bg))
  await page.reload()
  await expect(page.getByLabel('Light')).toBeChecked()
  expect(await background(page)).toBe(rgb(colors.light.bg))
})
