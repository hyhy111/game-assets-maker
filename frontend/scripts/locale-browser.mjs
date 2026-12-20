import { createRequire } from 'node:module'
import assert from 'node:assert/strict'
import { preview } from 'vite'

const { chromium } = createRequire(import.meta.url)('playwright-core')
const server = await preview({ preview: { host: '127.0.0.1', port: 0 } })
const browser = await chromium.launch({ channel: 'chrome', headless: true })
try {
  const p = await browser.newPage({ locale: 'ja-JP', viewport: { width: 1200, height: 700 } })
  p.setDefaultTimeout(10000)
  p.on('pageerror', (e) => console.log(e.message.slice(0, 100)))
  await p.route('**/*', (route) =>
    route.request().url().startsWith('http://127.0.0.1:') ? route.continue() : route.abort(),
  )
  await p.goto(server.resolvedUrls.local[0] + '#/login', { waitUntil: 'networkidle' })
  const button = p.locator('button[aria-haspopup=listbox]').first()
  const options = p.getByRole('option')
  const field = p.locator('input').first()

  await field.fill('draft@example.com')
  await p.context().setOffline(true)
  const lang = () => p.evaluate(() => document.documentElement.lang)
  assert.equal(await lang(), 'ja')
  await button.press('Enter')
  await options.first().waitFor()
  assert.equal(await options.count(), 13)
  await p.keyboard.press('Escape')
  await p.waitForFunction(() => document.activeElement.getAttribute('aria-haspopup') === 'listbox')
  await button.press('Enter')
  await options.first().waitFor()
  await p.keyboard.press('Home')
  await p.keyboard.press('ArrowDown')
  await p.keyboard.press('Enter')
  await p.waitForFunction(() => document.documentElement.lang === 'zh-CN')
  const codes = ['zh-CN', 'zh-TW', 'en', 'ja', 'ko', 'ru', 'es', 'pt-BR', 'de', 'fr', 'it', 'vi']
  for (const width of [1200, 800]) {
    await p.setViewportSize({ width, height: Math.round((700 * width) / 1200) })
    for (const [i, code] of codes.entries()) {
      await button.click()
      await options.first().waitFor()
      assert.equal(await p.locator('[role=option][aria-selected=true]').count(), 1)
      await options.nth(i + 1).click()
      assert.equal(await lang(), code)
      assert.equal(await field.inputValue(), 'draft@example.com')
      assert.equal(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    }
    console.log('PASS', width)
  }
  await p.context().setOffline(false)
  await p.reload({ waitUntil: 'networkidle' })
  assert.equal(await lang(), 'vi')
  await button.click()
  await options.first().click()
  assert.equal(await lang(), 'ja')
  console.log('PASS restart and auto')
} finally {
  await browser.close()
  server.httpServer.close()
}
