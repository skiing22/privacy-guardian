import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { waitForResult } from './helpers'

/** Demo visitors (ADR-0026): one click in, a sample scan, and nothing shared. */
test('a visitor scans a sample; the next visitor sees nothing of it', async ({ page, browser }) => {
  await page.goto('/login')
  await page.getByRole('button', { name: 'Open demo' }).click()
  await page.waitForURL('**/scans/new')
  await expect(page.getByText('Use invented data only.')).toBeVisible()
  const r = await new AxeBuilder({ page }).analyze()
  expect(r.violations.map((v) => v.id)).toEqual([])

  await page.getByRole('button', { name: 'Bank message' }).click()
  await page.getByRole('button', { name: 'Start scan' }).click()
  await page.waitForURL(/\/scans\/[0-9a-f-]{36}$/)
  const url = page.url()
  const cleaned = await (await waitForResult(page)).innerText()
  expect(cleaned).toContain('CARD_')
  expect(cleaned).not.toContain('4111 1111 1111 1111')

  const other = await (await browser.newContext()).newPage()
  await other.goto('/login')
  await other.getByRole('button', { name: 'Open demo' }).click()
  await other.waitForURL('**/scans/new')
  await other.goto(url)
  await expect(other.getByText('KYC update')).toHaveCount(0)
  await other.goto('/scans')
  await expect(other.getByText('No scans yet.')).toBeVisible()
})
