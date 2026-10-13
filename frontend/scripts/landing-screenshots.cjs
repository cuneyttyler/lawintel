// Regenerates the homepage screenshots in src/landing/images/.
//
// They are screenshots of the real application running locally, signed in
// as a local account. What is on them is what the app produced: the search
// results come from the local index, and the chat answer and the decision
// summary are written by whichever AI provider is configured (so running
// this makes two real model calls). Three things are replaced in the
// browser, and nothing is written for them:
//   - the account's name and address in the sidebar (a sample lawyer);
//   - the matter board, which shows sample matters (a new account has none);
//   - search results and precedent suggestions titled "[DEMO]", the development
//     seed data, are left out.
// The run does leave a chat and a petition draft in the account it signs in as.
//
// Needs `make dev` running and an AI provider configured:
//
// The chat is a chat about the first decision the search finds.
//
//   LANDING_USER=you@example.com LANDING_PASSWORD=... node scripts/landing-screenshots.cjs
//
// Optional: APP_URL (default http://localhost:5181), ONLY=search,chat,...
const path = require('path')
const { chromium } = require('@playwright/test')

const APP = process.env.APP_URL || 'http://localhost:5181'
const OUT = path.join(__dirname, '..', 'src', 'landing', 'images')
const ONLY = (process.env.ONLY || 'search,chat,decision,draft,matters').split(',')

const LAWYER = { email: 'ayse.demir@ornekhukuk.av.tr', username: 'aysedemir', first_name: 'Ayşe', last_name: 'Demir', tier: 'pro', is_staff: false, email_verified: true }
const QUERY = 'kira sözleşmesinin güncellenmesi'
const QUESTION = process.env.QUESTION || 'Bu karara göre, beş yıl dolmadan ekonomik sebeplerle kira uyarlama davası açılabilir mi?'

const day = (offset) => new Date(Date.now() - offset * 86400000).toISOString()
const matter = (id, title, client, stage, uyap) => ({
  id: `00000000-0000-4000-8000-00000000000${id}`, title, client_name: client, stage, case_file: uyap ? `00000000-0000-4000-8000-0000000000a${id}` : null,
  notes: '', created_at: day(40 - id), updated_at: day(id),
})
const MATTERS = [
  matter(1, 'Yılmaz / Kaya — kira tespiti', 'Mehmet Yılmaz', 'on_inceleme', false),
  matter(2, 'Aksoy İnşaat — eser sözleşmesi alacağı', 'Aksoy İnşaat Ltd. Şti.', 'on_inceleme', false),
  matter(3, 'Demirtaş — işe iade', 'Elif Demirtaş', 'dilekce_hazirligi', false),
  matter(4, 'İstanbul 12. Sulh Hukuk 2026/418', 'Zeynep Arslan', 'durusma_bekleniyor', false),
  matter(5, 'Ankara 7. İş Mahkemesi 2025/1093', 'Can Öztürk', 'durusma_bekleniyor', false),
  matter(6, 'Şahin — tahliye', 'Hasan Şahin', 'durusma_bekleniyor', false),
  matter(7, 'Bakırköy 3. Asliye Ticaret 2024/772', 'Marmara Gıda A.Ş.', 'karar', false),
  matter(8, 'Kurt — ecrimisil', 'Fatma Kurt', 'kapanis', false),
]

async function main() {
  const browser = await chromium.launch()
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, colorScheme: 'light', locale: 'tr-TR' })
  const page = await context.newPage()
  const shoot = async (name) => {
    await page.evaluate(() => window.scrollTo(0, 0))
    await page.screenshot({ path: path.join(OUT, `${name}.jpg`), type: 'jpeg', quality: 88 })
    console.log('captured', name)
  }

  await page.route('**/api/v1/auth/me/', async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), ...LAWYER } })
  })
  await page.route('**/api/v1/notifications/**', (route) => route.fulfill({ json: { count: 0, next: null, previous: null, results: [], unread: 0 } }))
  await page.route('**/api/v1/practice/matters/', (route) =>
    route.request().method() === 'GET' ? route.fulfill({ json: { count: MATTERS.length, next: null, previous: null, results: MATTERS } }) : route.continue())
  // Search results arrive as one server-sent `results` event; the seed data is dropped from it.
  await page.route('**/api/v1/documents/search-stream/**', async (route) => {
    const response = await route.fetch()
    const body = (await response.text()).split('\n\n').map((frame) => {
      if (!frame.startsWith('data: ')) return frame
      const event = JSON.parse(frame.slice(6))
      if (event.type !== 'results') return frame
      const kept = event.results.filter((r) => !r.title.startsWith('[DEMO]'))
      return 'data: ' + JSON.stringify({ ...event, results: kept, count: event.count - (event.results.length - kept.length) })
    }).join('\n\n')
    await route.fulfill({ response, body })
  })

  await page.route('**/api/v1/practice/drafts/suggest_precedents/', async (route) => {
    const response = await route.fetch()
    const body = await response.json()
    await route.fulfill({ response, json: { ...body, results: body.results.filter((r) => !r.title.startsWith('[DEMO]')) } })
  })

  await page.goto(APP + '/login')
  await page.getByLabel('E-posta').fill(process.env.LANDING_USER || '')
  await page.getByLabel('Şifre').fill(process.env.LANDING_PASSWORD || '')
  await page.getByRole('button', { name: 'Giriş Yap' }).click()
  await page.waitForURL(/\/arama/)

  let decisionHref = null
  if (ONLY.includes('search') || ONLY.includes('decision')) {
    await page.getByLabel('Karar içinde ara').fill(QUERY)
    await page.getByRole('button', { name: 'Ara', exact: true }).click()
    await page.locator('a[href^="/karar/"]').first().waitFor()
    await page.waitForTimeout(800)
    decisionHref = await page.locator('a[href^="/karar/"]').first().getAttribute('href')
    if (ONLY.includes('search')) await shoot('search')
  }

  if (ONLY.includes('decision') && decisionHref) {
    await page.setViewportSize({ width: 1040, height: 1000 })
    await page.goto(APP + decisionHref)
    const make = page.getByRole('button', { name: /Yapay zekâ özeti oluştur/ })
    await page.getByRole('heading', { level: 1 }).waitFor()
    await page.waitForTimeout(1500)
    if (await make.count()) {
      await make.click()
      await page.getByText('Özet hazırlanıyor…').waitFor({ state: 'detached', timeout: 180000 })
    }
    await page.waitForTimeout(1500)
    console.log('--- decision page ---\n' + (await page.locator('main').innerText()).slice(0, 1400) + '\n-------------------')
    await shoot('decision')
  }

  // A chat about the decision just opened: it answers from that document
  // alone, which is the assistant at its most checkable.
  if (ONLY.includes('chat') && decisionHref) {
    await page.setViewportSize({ width: 1040, height: 1120 })
    await page.goto(APP + decisionHref)
    await page.getByRole('button', { name: /Bu belge hakkında soru sor/ }).click()
    await page.waitForURL(/\/sohbet\/[0-9a-f-]{36}/)
    await page.locator('select').last().selectOption('plain')
    await page.getByLabel('Sorunuz').fill(QUESTION)
    await page.getByRole('button', { name: 'Gönder' }).click()
    const answer = page.getByTestId('assistant-message').last()
    await answer.locator('[data-testid="verification-ok"], [data-testid="verification-issues"]').first().waitFor({ timeout: 180000 })
    // Show the answer from its beginning: the question at the top of the pane.
    await page.getByText(QUESTION, { exact: true }).last().evaluate((el) => el.scrollIntoView({ block: 'start' }))
    await page.waitForTimeout(800)
    console.log('--- chat answer ---\n' + (await answer.innerText()) + '\n-------------------')
    await shoot('chat')
  }

  if (ONLY.includes('draft')) {
    await page.setViewportSize({ width: 1440, height: 960 })
    await page.goto(APP + '/dilekceler')
    await page.getByLabel('Şablon').selectOption('dava_dilekcesi')
    await page.getByLabel('Taslağın adı').fill('Kira bedelinin tespiti — dava dilekçesi')
    await page.getByLabel('Mahkeme', { exact: true }).fill('İSTANBUL NÖBETÇİ SULH HUKUK MAHKEMESİ')
    await page.getByLabel('Davacı', { exact: true }).fill('Mehmet Yılmaz')
    await page.getByLabel('Davalı', { exact: true }).fill('Ali Kaya')
    await page.getByLabel('Konu', { exact: true }).fill('Kira bedelinin tespiti istemidir.')
    await page.getByLabel('Açıklamalar', { exact: true }).fill(
      '1. Müvekkil, davalının kiracı olarak kullandığı taşınmazın malikidir. Taraflar arasındaki kira sözleşmesi 01.03.2019 tarihinde başlamıştır.\n'
      + '2. Beş yıllık kira süresi dolmuş, aylık kira bedeli emsal kira bedellerinin çok altında kalmıştır.')
    await page.getByLabel('Sonuç ve istem', { exact: true }).fill('Aylık kira bedelinin yeni kira döneminden itibaren emsal bedellere göre tespitine karar verilmesini talep ederiz')
    await page.getByRole('button', { name: 'Taslağı oluştur' }).click()
    await page.waitForURL(/\/dilekceler\/[0-9a-f-]{36}/)
    await page.getByLabel('Uyuşmazlığın konusu').fill('kira bedelinin tespiti')
    await page.getByRole('button', { name: 'Ara', exact: true }).click()
    await page.getByRole('button', { name: 'Atfı taslağa ekle' }).first().waitFor({ timeout: 60000 })
    await page.waitForTimeout(800)
    await shoot('draft')
  }

  if (ONLY.includes('matters')) {
    await page.setViewportSize({ width: 1440, height: 760 })
    await page.goto(APP + '/dosyalarim')
    await page.getByText(MATTERS[0].title).waitFor()
    await page.waitForTimeout(600)
    await shoot('matters')
  }

  await browser.close()
}

main().catch((error) => {
  console.error(error)
  process.exit(1)
})
