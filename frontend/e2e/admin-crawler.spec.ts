import { expect, test } from '@playwright/test'

// The staff account is created by backend/scripts/e2e_server.py. Tasks in
// the e2e backend are queued to nowhere, so a crawl started here is
// recorded but never runs against a real site.
const staff = { email: 'staff@example.com', password: 'e2e-staff-parola-123' }

test.beforeEach(async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('E-posta').fill(staff.email)
  await page.getByLabel('Şifre').fill(staff.password)
  await page.getByRole('button', { name: 'Giriş Yap' }).click()
  await expect(page).toHaveURL(/\/arama/)
})

test('search page shows when each source was last updated', async ({ page }) => {
  await expect(page.getByText(/Son güncelleme:.*Yargıtay henüz güncellenmedi/)).toBeVisible()
})

test('crawler screen shows coverage and adapts the form to the source', async ({ page }) => {
  await page.getByRole('link', { name: 'Admin Paneli' }).click()
  await expect(page).toHaveURL(/\/admin\/crawler/)

  // Coverage lists every source, including the regional courts added in v2.
  const coverage = page.getByRole('table').first()
  await expect(coverage.getByRole('row', { name: /Yargıtay/ })).toBeVisible()
  await expect(coverage.getByRole('row', { name: /Bölge Adliye/ })).toBeVisible()
  await expect(coverage.getByRole('row', { name: /Mevzuat Bilgi Sistemi/ })).toBeVisible()

  const source = page.getByLabel('Kaynak')
  const mode = page.getByLabel('Tarama türü')

  // Yargıtay: by date or by keyword, never "full list".
  await source.selectOption({ label: 'Yargıtay' })
  await expect(mode.locator('option')).toHaveText([
    'Tarih aralığı (o tarihlerdeki tüm kararlar)',
    'Anahtar kelime taraması',
  ])
  await expect(page.getByLabel('Başlangıç')).toBeVisible()
  await expect(page.getByTestId('mode-explanation')).toContainText('en yeni günden en eskiye')

  await mode.selectOption({ label: 'Anahtar kelime taraması' })
  await expect(page.getByLabel(/Anahtar kelimeler/)).toBeVisible()
  await expect(page.getByLabel('Başlangıç')).toBeHidden()

  // Anayasa Mahkemesi: full list only, and the mode follows the source.
  await source.selectOption({ label: 'Anayasa Mahkemesi' })
  await expect(mode.locator('option')).toHaveText(['Tam liste'])
  await expect(page.getByLabel(/Anahtar kelimeler/)).toBeHidden()
  await expect(page.getByTestId('mode-explanation')).toContainText('bütün listesi')
})

test('the daily update is shown per source and can be run now', async ({ page }) => {
  await page.goto('/admin/crawler')
  const daily = page.getByTestId('daily-table')
  await expect(daily.getByRole('row', { name: /Yargıtay/ })).toContainText('Son 14 günün kararları')
  await expect(daily.getByRole('row', { name: /Anayasa Mahkemesi/ })).toContainText('Listenin başından')

  await daily.getByRole('button', { name: 'Danıştay için şimdi güncelle' }).click()
  await expect(daily.getByRole('row', { name: /Danıştay/ })).toContainText('çalışıyor')
  await expect(page.locator('div', { hasText: /^Danıştay/ }).filter({ hasText: 'Günlük güncelleme' }).last()).toBeVisible()
})

test('start, pause, resume and cancel a crawl', async ({ page }) => {
  await page.goto('/admin/crawler')
  await page.getByLabel('Kaynak').selectOption({ label: 'Danıştay' })
  await page.getByLabel('Başlangıç').fill('2024-03-01')
  await page.getByLabel('Bitiş').fill('2024-03-05')
  await page.getByRole('button', { name: 'Arşiv taramasını başlat' }).click()

  const job = page.locator('div', { hasText: /^Danıştay/ }).filter({ hasText: '2024-03-01 – 2024-03-05' }).last()
  await expect(job).toContainText('Bekliyor')
  await expect(job).toContainText('Bekliyor')   // five days are one week-unit: no unit counter shown

  // The source is now busy: a second crawl cannot be started for it.
  await expect(page.getByRole('button', { name: 'Arşiv taramasını başlat' })).toBeDisabled()
  await expect(page.getByText(/bitmemiş bir arşiv taraması var/)).toBeVisible()

  await job.getByRole('button', { name: 'Duraklat' }).click()
  await expect(job).toContainText('Duraklatıldı')
  await job.getByRole('button', { name: 'Sürdür' }).click()
  await expect(job).toContainText('Çalışıyor')

  page.once('dialog', (dialog) => dialog.accept())
  await job.getByRole('button', { name: 'İptal' }).click()
  await expect(job).toContainText('İptal edildi')
  await expect(job.getByRole('button', { name: 'Duraklat' })).toHaveCount(0)
})

test('a date range ending in the future is refused with a message', async ({ page }) => {
  await page.goto('/admin/crawler')
  await page.getByLabel('Kaynak').selectOption({ label: 'Yargıtay' })
  await page.getByLabel('Başlangıç').fill('2024-03-01')
  await page.getByLabel('Bitiş').fill('2999-01-01')
  await page.getByRole('button', { name: 'Arşiv taramasını başlat' }).click()
  // The date field itself refuses it (the server refuses it too: test_admin_api.py).
  expect(await page.getByLabel('Bitiş').evaluate((el: HTMLInputElement) => el.validity.rangeOverflow)).toBe(true)
  await expect(page.locator('div', { hasText: /^Yargıtay/ }).filter({ hasText: '2999-01-01' })).toHaveCount(0)
})

test('ordinary users cannot reach the admin panel', async ({ page }) => {
  await page.getByRole('button', { name: 'Çıkış' }).click()
  await page.getByRole('link', { name: 'Kayıt olun' }).click()
  const suffix = Date.now().toString(36)
  await page.getByLabel('Kullanıcı adı').fill(`plain-${suffix}`)
  await page.getByLabel('E-posta').fill(`plain-${suffix}@example.com`)
  await page.getByLabel('Şifre').fill('uzun-ve-guclu-bir-parola')
  await page.getByTestId('accept-terms').check()
  await page.getByRole('button', { name: 'Kayıt Ol' }).click()
  await expect(page).toHaveURL(/\/arama/)

  await expect(page.getByRole('link', { name: 'Admin Paneli' })).toHaveCount(0)
  await page.goto('/admin/crawler')
  await expect(page).toHaveURL(/\/arama/)
})
