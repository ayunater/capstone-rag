// Regression check for the cited-page pane, through real Edge:
//
//   python -m src.server --port 8777   # then
//   node scripts/pane-check.mjs
//
// It asks a question, opens the third source row, then an [n] marker, and
// checks that each click changes the page URL *and* that the image loads.
// This is the check that caught a source object ({doc_id}) being passed where
// the pane expected {doc, page}, which requested doc=undefined and 404'd.
import { chromium } from 'playwright'

const base = process.env.SHOT_URL || 'http://127.0.0.1:8777/'
const browser = await chromium.launch({ channel: 'msedge', headless: true })
const page = await browser.newPage({ viewport: { width: 1260, height: 820 } })
const problems = []
page.on('pageerror', (error) => problems.push(String(error)))
page.on('console', (message) => {
  if (message.type() === 'error') problems.push(message.text())
})

await page.goto(base)
await page.waitForSelector('.empty')
await page.locator('.prompt').fill('What is a process?')
await page.keyboard.press('Enter')
await page.waitForSelector('.sourcerow')
await page.waitForSelector('.pageimg.ready', { timeout: 60000 })

async function assertPage(label, expectedDoc, expectedPage) {
  const chip = await page.locator('.panechip').innerText()
  const src = await page.locator('.pageimg').getAttribute('src')
  const size = await page
    .locator('.pageimg')
    .evaluate((img) => `${img.naturalWidth}x${img.naturalHeight}`)
  console.log(label, '|', chip, '|', src, '|', size)
  if (!chip.includes(expectedDoc) || !chip.includes(`p${expectedPage}`)) {
    problems.push(`${label}: pane chip is ${chip}`)
  }
  if (!src.includes(`doc=${expectedDoc}`) || !src.includes(`page=${expectedPage}`)) {
    problems.push(`${label}: image src is ${src}`)
  }
  if (size === '0x0') problems.push(`${label}: image did not load`)
}

const sources = await page.locator('.sourcerow').count()
if (sources < 3) problems.push(`only ${sources} source rows`)

await assertPage('first source', 'ostep-cpu-intro', 10)
await page.locator('.sourcerow').nth(2).click()
await page.waitForTimeout(600)
await assertPage('third row', 'ostep-cpu-intro', 9)

await page.locator('.cite').nth(1).click()
await page.waitForTimeout(600)
await assertPage('citation marker', 'ostep-cpu-intro', 10)

await page.locator('.pagebutton').click()
await page.waitForSelector('.lightbox')
const enlarged = await page
  .locator('.lightboximg')
  .evaluate((img) => `${img.naturalWidth}x${img.naturalHeight}`)
console.log('lightbox |', enlarged)
if (enlarged === '0x0') problems.push('lightbox image did not load')
await page.keyboard.press('Escape')
await page.waitForSelector('.lightbox', { state: 'detached' })

await browser.close()
if (problems.length > 0) {
  console.error('problems:', problems)
  process.exit(1)
}
console.log('pane check: ok')
