// Screenshot the running window through real Edge, for the visual check.
//
//   python -m src.server            # in one terminal
//   node scripts/shot.mjs out.png                     # empty state
//   node scripts/shot.mjs out.png "What is a process?" # ask, wait, screenshot
//   SHOT_ROUTE=Documents node scripts/shot.mjs out.png  # another nav page
//
// Uses the installed Edge (channel: msedge) instead of downloading a browser.
import { chromium } from 'playwright'

const base = process.env.SHOT_URL || 'http://127.0.0.1:8765/'
const out = process.argv[2] || 'ui.png'
const ask = process.argv[3] || ''
const route = process.env.SHOT_ROUTE || ''

const browser = await chromium.launch({ channel: 'msedge', headless: true })
const context = await browser.newContext({
  viewport: { width: 1260, height: 820 },
  deviceScaleFactor: 1,
})
const page = await context.newPage()

const problems = []
page.on('pageerror', (error) => problems.push(`pageerror: ${error}`))
page.on('console', (message) => {
  if (message.type() === 'error') problems.push(`console: ${message.text()}`)
})

await page.goto(base, { waitUntil: 'load' })
await page.waitForSelector('.empty', { timeout: 15000 })
await page.waitForTimeout(400)

if (route) {
  await page.locator('.navitem', { hasText: route }).click()
  await page.waitForTimeout(700)
}

if (ask) {
  const suggestion = page.locator('.sugg').filter({ hasText: ask })
  if ((await suggestion.count()) > 0) {
    await suggestion.first().click()
  } else {
    await page.locator('.prompt').fill(ask)
  }
  await page.keyboard.press('Enter')

  if (process.env.SHOT_STOPPED) {
    // Stop mid-answer: wait for enough painted text to see the partial reply,
    // then press Stop and let the note appear.
    await page.waitForFunction(
      () => (document.querySelector('.answer .ansbody')?.innerText || '').length > 120,
      undefined,
      { timeout: 180000 },
    )
    await page.locator('.send.stop').click()
    await page.waitForSelector('.stopped', { timeout: 20000 })
    await page.waitForTimeout(400)
    console.log('status:', await page.locator('.status').innerText())
  } else {
    await page.waitForSelector('.sourcerow', { timeout: 180000 })
    await page.waitForSelector('.pageimg.ready', { timeout: 60000 }).catch(() => {
      problems.push('the cited page image never finished loading')
    })
    await page.waitForTimeout(500)
    console.log(
      'status:',
      await page.locator('.status').innerText(),
      '| rows:',
      await page.locator('.sourcerow').count(),
    )
  }
}

if (process.env.SHOT_ZOOM) {
  await page.locator('.pagebutton').click()
  await page.waitForSelector('.lightboximg')
  await page.waitForTimeout(300)
}

if (process.env.SHOT_WAIT) {
  await page
    .waitForSelector(process.env.SHOT_WAIT, { timeout: 30000 })
    .catch(() => problems.push(`${process.env.SHOT_WAIT} never appeared`))
  await page.waitForTimeout(300)
}

await page.screenshot({ path: out })
console.log(JSON.stringify({ out, problems }, null, 2))
await browser.close()
