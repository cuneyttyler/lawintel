import { expect, test, type Page } from '@playwright/test'

// Phase 6: summaries, uploads, drafting and export, the library and matter
// completions, and the phone layout. AI calls go to the deterministic
// stand-in model (see chat.spec.ts).
const suffix = Date.now().toString(36)
const account = { username: `p6-${suffix}`, email: `p6-${suffix}@example.com`, password: 'uzun-ve-guclu-bir-parola' }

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

async function login(page: Page) {
  await page.goto('/login')
  await page.getByLabel('E-posta').fill(account.email)
  await page.getByLabel('Şifre').fill(account.password)
  await page.getByRole('button', { name: 'Giriş Yap' }).click()
  await expect(page).toHaveURL(/\/arama/)
}

const nav = (page: Page, name: string) => page.locator('nav').getByRole('link', { name })

async function openDecision(page: Page) {
  await page.getByLabel('Karar içinde ara').fill('kira sözleşmesinin feshi')
  await page.getByRole('button', { name: 'Ara', exact: true }).click()
  await page.getByRole('link', { name: /Kira Sözleşmesinin Feshi/ }).first().click()
  await expect(page).toHaveURL(/\/karar\//)
}

test('a decision gets an AI summary on request, kept for next time', async ({ page }) => {
  await login(page)
  await openDecision(page)

  const summary = page.getByTestId('document-summary')
  await summary.getByRole('button', { name: /Yapay zekâ özeti oluştur/ }).click()
  await expect(summary).toContainText('Deneme özeti: karar kira ilişkisine dairdir.')
  await expect(summary).toContainText('Uyuşmazlık: Kira sözleşmesinden doğan uyuşmazlık.')
  await expect(summary).toContainText('Sonuç: Bozma')
  await expect(summary).toContainText('yapay zekâ tarafından yazıldı')

  await page.reload()
  await expect(page.getByTestId('document-summary')).toContainText('Deneme özeti')
  await expect(page.getByRole('button', { name: /Yapay zekâ özeti oluştur/ })).toHaveCount(0)
})

test('a decision can be filed in the library and linked to a matter', async ({ page }) => {
  await login(page)

  // A folder and a matter to file things under.
  await nav(page, 'Kütüphane').click()
  await page.getByRole('button', { name: '+ Yeni klasör' }).click()
  await page.getByLabel('Yeni klasörün adı').fill('Kira')
  await page.getByRole('button', { name: 'Klasörü oluştur' }).click()
  await expect(page.getByRole('button', { name: /📁 Kira/ })).toBeVisible()

  await nav(page, 'Dosyalarım').click()
  await page.getByRole('button', { name: '+ Yeni Dosya' }).click()
  await page.locator('form input').first().fill('Yılmaz kira davası')
  await page.getByRole('button', { name: 'Oluştur' }).click()
  await expect(page.getByRole('link', { name: 'Yılmaz kira davası' })).toBeVisible()

  await nav(page, 'Karar Arama').click()
  await openDecision(page)

  await page.getByRole('button', { name: /Kütüphaneye ekle/ }).click()
  await page.getByLabel('Klasör', { exact: true }).selectOption({ label: 'Kira' })
  await page.getByLabel('Not', { exact: true }).fill('İhtar şartı için emsal')
  await page.getByLabel(/Etiketler/).fill('tahliye, #temerrüt')
  await page.getByRole('button', { name: 'Kaydet', exact: true }).click()
  await expect(page.getByRole('button', { name: '✓ Kaydedildi' })).toBeVisible()

  await page.getByRole('button', { name: /Dosyaya ekle/ }).click()
  await page.getByLabel('Hangi dosyaya?').selectOption({ label: 'Yılmaz kira davası' })
  await page.getByRole('button', { name: 'Ekle', exact: true }).click()
  await expect(page.getByText('"Yılmaz kira davası" dosyasına eklendi.')).toBeVisible()

  // It shows on the matter…
  await nav(page, 'Dosyalarım').click()
  await page.getByRole('link', { name: 'Yılmaz kira davası' }).click()
  await expect(page.getByRole('link', { name: /Kira Sözleşmesinin Feshi/ })).toBeVisible()

  // …and in the library folder, with its note and tags.
  await nav(page, 'Kütüphane').click()
  await page.getByRole('button', { name: /📁 Kira/ }).click()
  await expect(page.getByText('İhtar şartı için emsal')).toBeVisible()
  await expect(page.getByText('#tahliye')).toBeVisible()
  await expect(page.getByText('#temerrüt')).toBeVisible()
})

test('library items and folders can be edited', async ({ page }) => {
  await login(page)
  await nav(page, 'Kütüphane').click()
  await page.getByRole('button', { name: 'Düzenle' }).first().click()
  await page.getByLabel('Not', { exact: true }).fill('Not güncellendi')
  await page.getByLabel('Klasör', { exact: true }).selectOption({ label: 'Klasörsüz' })
  await page.getByRole('button', { name: 'Kaydet', exact: true }).click()
  await expect(page.getByText('Not güncellendi')).toBeVisible()

  // The folder is now empty; rename it, then delete it.
  page.once('dialog', (dialog) => dialog.accept('Kira hukuku'))
  await page.getByRole('button', { name: 'Kira klasörünü yeniden adlandır' }).click()
  await expect(page.getByRole('button', { name: /📁 Kira hukuku/ })).toContainText('0')

  page.once('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: 'Kira hukuku klasörünü sil' }).click()
  await expect(page.getByRole('button', { name: /📁 Kira hukuku/ })).toHaveCount(0)
  await expect(page.getByText('Not güncellendi')).toBeVisible() // the document stayed in the library
})

test('a matter can be renamed', async ({ page }) => {
  await login(page)
  await nav(page, 'Dosyalarım').click()
  await page.getByRole('link', { name: 'Yılmaz kira davası' }).click()

  await page.getByRole('button', { name: 'Düzenle' }).first().click()
  await page.getByLabel('Dosya başlığı').fill('Yılmaz — tahliye davası')
  await page.getByLabel('Müvekkil').fill('Ayşe Yılmaz')
  await page.getByRole('button', { name: 'Kaydet', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Yılmaz — tahliye davası' })).toBeVisible()
  await expect(page.getByText('Ayşe Yılmaz')).toBeVisible()
})

test('an uploaded document can be read, analysed, searched against and asked about', async ({ page }) => {
  await login(page)
  await nav(page, 'Belgelerim').click()
  await expect(page.getByText('Henüz belge yüklemediniz.')).toBeVisible()

  const text =
    'Kira bedelinin tespiti talebidir. Kiracı kira bedelini ödememiştir. ' +
    'Kira sözleşmesinin feshi ve kiralananın tahliyesi talep edilmektedir. '
  await page.getByLabel('Belge yükle').setInputFiles({
    name: 'İhtarname.txt', mimeType: 'text/plain', buffer: Buffer.from(text.repeat(4), 'utf-8'),
  })

  await expect(page).toHaveURL(/\/belgelerim\/[0-9a-f-]{36}/)
  await expect(page.getByRole('heading', { name: 'İhtarname' })).toBeVisible()
  await expect(page.getByText('Kira bedelinin tespiti talebidir.').first()).toBeVisible()

  await page.getByRole('button', { name: /Özet ve kronoloji çıkar/ }).click()
  const analysis = page.getByTestId('upload-analysis')
  await expect(analysis).toContainText('Belgede bir alacak talebi anlatılmaktadır.')
  await expect(analysis).toContainText('14.03.2023 — İhtarname gönderildi')
  await expect(analysis).toContainText('02.05.2023 — Dava açıldı')

  await page.getByRole('button', { name: /İlgili emsalleri bul/ }).click()
  const precedents = page.getByTestId('upload-precedents')
  await expect(precedents.getByRole('link').first()).toBeVisible()
  await expect(precedents).toContainText('terimlerle arandı')

  await page.getByRole('button', { name: /Bu belge hakkında soru sor/ }).click()
  await expect(page).toHaveURL(/\/sohbet\//)
  await page.getByLabel('Sorunuz').fill('Ne talep ediliyor?')
  await page.getByRole('button', { name: 'Gönder' }).click()
  const answer = page.getByTestId('assistant-message').last()
  await expect(answer.getByText('İhtarname', { exact: true })).toBeVisible() // the upload is the source
})

test('a file type that cannot be read is refused with a reason', async ({ page }) => {
  await login(page)
  await nav(page, 'Belgelerim').click()
  await page.getByLabel('Belge yükle').setInputFiles({ name: 'foto.png', mimeType: 'image/png', buffer: Buffer.from('x') })
  await expect(page.getByRole('alert')).toContainText('Yalnızca PDF, Word (.docx), UDF ve düz metin')
  await expect(page).toHaveURL(/\/belgelerim$/)
})

test('a petition is drafted from a template, supported with precedents and exported', async ({ page }) => {
  await login(page)
  await nav(page, 'Dilekçeler').click()

  await page.getByLabel('Şablon').selectOption({ label: 'Dava Dilekçesi (Genel)' })
  await page.getByLabel('Taslağın adı').fill('Yılmaz — dava dilekçesi')
  await page.getByLabel('Mahkeme').fill('İSTANBUL 3. SULH HUKUK MAHKEMESİ')
  await page.getByLabel('Davacı').fill('Ayşe Yılmaz')
  await page.getByLabel('Konu').fill('kira sözleşmesinin feshi ve tahliye')
  await page.getByLabel('Açıklamalar').fill('Kiracı üç aydır kira bedelini ödememektedir; ihtarname gönderilmiştir.')
  await page.getByRole('button', { name: 'Taslağı oluştur' }).click()

  await expect(page).toHaveURL(/\/dilekceler\/[0-9a-f-]{36}/)
  const editor = page.getByLabel('Dilekçe metni')
  await expect(editor).toHaveValue(/İSTANBUL 3\. SULH HUKUK MAHKEMESİ SAYIN HÂKİMLİĞİ'NE/)
  await expect(editor).toHaveValue(/DAVACI\s+: Ayşe Yılmaz/)
  await expect(editor).toHaveValue(/\[davali_adi\]/) // a field left blank stays visible
  await expect(page.getByRole('note')).toContainText('Bu bir taslaktır')

  // Precedents: searched with the subject, cited with one click.
  await page.getByRole('button', { name: 'Ara', exact: true }).click()
  const citation = page.getByRole('button', { name: 'Atfı taslağa ekle' }).first()
  await expect(citation).toBeVisible()
  await citation.click()
  await expect(editor).toHaveValue(/Hukuk Dairesi.*E\. \d{4}\/\d+/)

  // The AI-written section arrives with its unverifiable reference called out.
  await page.getByRole('button', { name: /Öneri yaz/ }).click()
  const section = page.getByTestId('drafted-section')
  await expect(section).toContainText('Davalı, kira bedelini ödememiştir.')
  await expect(section.getByRole('alert')).toContainText('2019/4455')
  await section.getByRole('button', { name: 'Öneriyi taslağa ekle' }).click()
  await expect(editor).toHaveValue(/1\. Davalı, kira bedelini ödememiştir\./)

  // Typing saves by itself.
  await editor.press('Control+End')
  await editor.pressSequentially('\nEk açıklama.')
  await expect(page.getByTestId('save-state')).toHaveText('✓ Kaydedildi', { timeout: 15_000 })

  // Word export downloads a real file named after the draft.
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: 'Word olarak indir' }).click(),
  ])
  expect(download.suggestedFilename()).toBe('Yılmaz — dava dilekçesi.docx')
  const [udf] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: /UDF olarak indir/ }).click(),
  ])
  expect(udf.suggestedFilename()).toBe('Yılmaz — dava dilekçesi.udf')

  // The edits survived, and the draft is listed.
  await page.reload()
  await expect(page.getByLabel('Dilekçe metni')).toHaveValue(/Ek açıklama\./)
  await page.getByRole('link', { name: '← Dilekçelere dön' }).click()
  await expect(page.getByRole('link', { name: 'Yılmaz — dava dilekçesi' })).toBeVisible()
})

test.describe('on a phone', () => {
  test.use({ viewport: { width: 390, height: 780 } })

  test('navigation is a drawer and pages fit the screen', async ({ page }) => {
    await login(page)

    // The sidebar is not on screen until the menu is opened.
    await expect(page.locator('nav')).toBeHidden()
    await page.getByRole('button', { name: 'Menüyü aç' }).click()
    await expect(page.locator('nav')).toBeVisible()
    await nav(page, 'Dosyalarım').click()
    await expect(page.locator('nav')).toBeHidden() // choosing a page closes it
    await expect(page.getByRole('heading', { name: 'Dosyalarım' })).toBeVisible()

    // No page scrolls sideways.
    for (const path of ['/arama', '/mevzuat', '/dosyalarim', '/kutuphane', '/gorevler', '/hesaplama-araclari',
      '/belgelerim', '/dilekceler', '/ayarlar', '/bildirimler', '/sohbet']) {
      await page.goto(path)
      await expect(page.locator('main')).toBeVisible()
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
      expect(overflow, `${path} scrolls sideways by ${overflow}px`).toBeLessThanOrEqual(1)
    }

    // Chat: the session list is reachable.
    await page.goto('/sohbet')
    await page.getByRole('button', { name: 'Sohbetlerim' }).click()
    await expect(page.getByRole('button', { name: '+ Yeni sohbet' })).toBeVisible()
  })
})
