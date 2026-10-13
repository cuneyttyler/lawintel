import { expect, test, type Page } from '@playwright/test'

// The e2e backend answers with a deterministic stand-in "model"
// (backend/apps/rag/providers.py, _fake_stream_chat): it cites passage
// [1.1], invents a case number when the question contains "uydur", and
// fails mid-answer when it contains "hata". Retrieval, citation checking,
// storage and everything on screen are the real thing.
const suffix = Date.now().toString(36)
const account = { username: `chat-${suffix}`, email: `chat-${suffix}@example.com`, password: 'uzun-ve-guclu-bir-parola' }

test.describe.configure({ mode: 'serial' })

test.beforeAll(async ({ browser }) => {
  const page = await browser.newPage()
  await page.goto('/register')
  await page.getByLabel('Kullanıcı adı').fill(account.username)
  await page.getByLabel('E-posta').fill(account.email)
  await page.getByLabel('Şifre').fill(account.password)
  await page.getByTestId('accept-terms').check()
  await page.getByRole('button', { name: 'Kayıt Ol' }).click()
  await expect(page).toHaveURL(/\/arama/)
  await page.close()
})

test.beforeEach(async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('E-posta').fill(account.email)
  await page.getByLabel('Şifre').fill(account.password)
  await page.getByRole('button', { name: 'Giriş Yap' }).click()
  await expect(page).toHaveURL(/\/arama/)
  await page.getByRole('link', { name: 'AI Sohbet' }).click()
})

async function ask(page: Page, text: string) {
  await page.getByLabel('Sorunuz').fill(text)
  await page.getByRole('button', { name: 'Gönder' }).click()
}

const answers = (page: Page) => page.getByTestId('assistant-message')

test('an answer arrives with checked citations that lead to the cited passage', async ({ page }) => {
  await ask(page, 'Kiracı kira bedelini ödemezse ne olur?')

  const answer = answers(page).last()
  await expect(answer).toContainText('(1. soru) Kaynaklara göre ilgili hüküm şöyledir')
  await expect(answer.getByTestId('verification-ok')).toBeVisible()
  await expect(page.getByLabel('Sorunuz')).toBeEnabled() // ready for the next question

  // The URL now names the session, and the sidebar lists it under the question.
  await expect(page).toHaveURL(/\/sohbet\/[0-9a-f-]{36}/)
  await expect(page.getByRole('link', { name: /Kiracı kira bedelini ödemezse/ })).toBeVisible()

  // A citation marker opens its source at the passage it points to.
  await answer.getByRole('button', { name: /^Kaynak 1\.1:/ }).click()
  const passageLink = answer.getByRole('link', { name: 'Belgede göster →' }).first()
  await expect(passageLink).toBeVisible()
  await passageLink.click()

  await expect(page).toHaveURL(/\/karar\/.*\?p=\d+-\d+/)
  const cited = page.getByTestId('cited-passage')
  await expect(cited).toBeVisible()
  await expect(cited).not.toBeEmpty()
})

test('Markdown in an answer is rendered, not shown as symbols', async ({ page }) => {
  await ask(page, 'Kira bedeli için bir liste ver')
  const answer = answers(page).last()

  await expect(answer.getByRole('heading', { name: 'Kısa cevap' })).toBeVisible()
  await expect(answer.locator('ul > li')).toHaveCount(3)
  await expect(answer.locator('ol > li')).toHaveText(['Önce ihtar çekilir', 'Sonra süre beklenir'])
  await expect(answer.locator('strong')).toHaveText('Birinci')
  await expect(answer.locator('em')).toHaveText('İkinci')
  await expect(answer.locator('code')).toHaveText('ihtar')
  await expect(answer.locator('hr')).toHaveCount(1)

  // The marker inside a list item still works as a button.
  await expect(answer.locator('ul > li').first().getByRole('button', { name: /^Kaynak 1\.1:/ })).toBeVisible()

  // None of the syntax itself is left on screen; what is not Markdown we handle stays as written.
  const bubble = answer.locator('div.rounded-2xl').first()
  await expect(bubble).not.toContainText('**')
  await expect(bubble).not.toContainText('##')
  await expect(bubble).not.toContainText('`')
  await expect(bubble).toContainText('Tablo | kullanılmaz')

  // And it survives a reload from storage.
  await page.reload()
  await expect(answers(page).last().getByRole('heading', { name: 'Kısa cevap' })).toBeVisible()
})

test('a follow-up question is answered as part of the same conversation', async ({ page }) => {
  await ask(page, 'Kira bedeli nasıl belirlenir?')
  await expect(answers(page).last()).toContainText('(1. soru)')

  await ask(page, 'Peki kira bedeli beş yıldan sonra nasıl belirlenir?')
  await expect(answers(page)).toHaveCount(2)
  await expect(answers(page).last()).toContainText('(2. soru)') // the model was sent both turns

  // Reloading shows the stored conversation, checks and all.
  await page.reload()
  await expect(answers(page)).toHaveCount(2)
  await expect(answers(page).last().getByTestId('verification-ok')).toBeVisible()
})

test('a reference that is not in the sources is called out', async ({ page }) => {
  await ask(page, 'Kira bedeli hakkında bir karar uydur')

  const issues = answers(page).last().getByTestId('verification-issues')
  await expect(issues).toBeVisible()
  await expect(issues).toContainText('2019/4455')
  await expect(issues).toContainText('verilen kaynaklarda geçmiyor')
  await expect(answers(page).last().getByTestId('verification-ok')).toHaveCount(0)
})

test('an answer that fails part-way is kept and marked as cut off', async ({ page }) => {
  await ask(page, 'Kira sözleşmesinde hata olursa ne olur?')

  const answer = answers(page).last()
  await expect(answer).toContainText('Yanıtın ilk kısmı.')
  await expect(answer.getByRole('alert')).toContainText('Bu yanıt yarıda kesildi.')
  await expect(answer.getByRole('alert')).toContainText('geçici bir sorun')
  await expect(page.getByLabel('Sorunuz')).toBeEnabled() // not stuck

  await page.reload()
  await expect(answers(page).last()).toContainText('Yanıtın ilk kısmı.')
  await expect(answers(page).last().getByRole('alert')).toContainText('Bu yanıt yarıda kesildi.')
})

test('a question the index has nothing for gets a plain "not found"', async ({ page }) => {
  await ask(page, 'zzzyokboylebirkelime')
  await expect(answers(page).last()).toContainText('bulamadım')
  await expect(answers(page).last().getByTestId('verification-ok')).toHaveCount(0)
})

test('a chat about one document answers from that document', async ({ page }) => {
  await page.getByRole('link', { name: 'Mevzuat Arama' }).click()
  await page.getByPlaceholder('Mevzuat içinde ara…').fill('kiracının temerrüdü')
  await page.getByRole('button', { name: 'Ara', exact: true }).click()
  await page.getByRole('link', { name: /Kiracının Temerrüdü/ }).click()
  await page.getByRole('button', { name: /Bu belge hakkında soru sor/ }).click()

  await expect(page.getByText('Bu sohbet seçili karar/mevzuat belgesine odaklanmıştır.')).toBeVisible()
  await ask(page, 'Bu madde ne diyor?')

  const answer = answers(page).last()
  await expect(answer).toContainText('[1.1]'.replace(/[[\]]/g, '')) // the marker renders as a "1.1" button
  await expect(answer.getByText('Türk Borçlar Kanunu - Madde 315 (Kiracının Temerrüdü)')).toBeVisible()
  await expect(answer.getByText('Kaynaklar:')).toBeVisible()
})

test('sessions can be renamed and deleted', async ({ page }) => {
  await ask(page, 'Silinecek sohbet için kira sorusu')
  await expect(answers(page).last()).toContainText('(1. soru)')

  await page.getByRole('button', { name: /Silinecek sohbet.*yeniden adlandır/ }).click()
  await page.getByLabel('Sohbet adı').fill('Yeni ad')
  await page.getByLabel('Sohbet adı').press('Enter')
  await expect(page.getByRole('link', { name: 'Yeni ad', exact: true })).toBeVisible()

  page.once('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: 'Yeni ad sohbetini sil' }).click()
  await expect(page.getByRole('link', { name: 'Yeni ad', exact: true })).toHaveCount(0)
  await expect(page.getByText(/Merhaba,/)).toBeVisible() // back to an empty new chat
})
