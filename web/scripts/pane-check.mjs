// Regression check for the cited-page pane, through real Edge:
//
//   python -m src.server --port 8777   # then
//   node scripts/pane-check.mjs
//
// It asks a question, opens a source row, then an [n] marker, and checks that
// each click opens *that row's* page and that the image loads. Expected values
// are read from the clicked row rather than hard-coded, because sources are
// sorted cited-first and the order changes with the answer.
//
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
await page.waitForSelector('.sourcerow', { timeout: 120000 })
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

const rows = await page.locator('.sourcerow').evaluateAll((els) =>
  els.map((el) => ({
    marker: el.querySelector('.marker')?.textContent?.trim(),
    doc: el.querySelector('.srcdoc')?.textContent?.trim(),
    page: Number(el.querySelector('.pagepill')?.textContent?.replace(/^p/, '')),
  })),
)

if (rows.length < 3) problems.push(`only ${rows.length} source rows`)

// The answer opens the first cited page (the list is cited-first), so the
// first row is what the pane should already show.
await assertPage('first source', rows[0].doc, rows[0].page)

await page.locator('.sourcerow').nth(2).click()
await page.waitForTimeout(600)
await assertPage('third row', rows[2].doc, rows[2].page)

const cite = page.locator('.cite').nth(1)
const marker = (await cite.innerText()).trim()
await cite.click()
await page.waitForTimeout(600)
const cited = rows.find((row) => row.marker === marker)
if (!cited) problems.push(`no source row for marker ${marker}`)
else await assertPage('citation marker', cited.doc, cited.page)

await page.locator('.pagebutton').click()
await page.waitForSelector('.lightbox')
const enlarged = await page
  .locator('.lightboximg')
  .evaluate((img) => `${img.naturalWidth}x${img.naturalHeight}`)
console.log('lightbox |', enlarged)
if (enlarged === '0x0') problems.push('lightbox image did not load')

// A tall page must scroll at its own size instead of being shrunk to fit.
const box = await page
  .locator('.lightbox')
  .evaluate((el) => ({ scroll: el.scrollHeight, client: el.clientHeight }))
await page.locator('.lightbox').evaluate((el) => el.scrollTo(0, el.scrollHeight))
const scrolled = await page.locator('.lightbox').evaluate((el) => el.scrollTop)
console.log('lightbox scroll |', box.scroll, '>', box.client, '| top', scrolled)
if (box.scroll <= box.client) problems.push('lightbox does not scroll')
if (scrolled <= 0) problems.push('lightbox did not scroll')

await page.keyboard.press('Escape')
await page.waitForSelector('.lightbox', { state: 'detached' })

await browser.close()
if (problems.length > 0) {
  console.error('problems:', problems)
  process.exit(1)
}
console.log('pane check: ok')
