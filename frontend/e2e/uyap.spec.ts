import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

// Everything a UYAP sync sets in motion in the app, driven the way the
// browser extension drives it: a device token created in Ayarlar, then
// calls to the sync API with that token. What is NOT covered here is the
// extension reading UYAP itself, which needs a real UYAP session.
const API = 'http://127.0.0.1:5011/api/v1'
const suffix = Date.now().toString(36)
const account = { username: `uyap-${suffix}`, email: `uyap-${suffix}@example.com`, password: 'uzun-ve-guclu-bir-parola' }

test.describe.configure({ mode: 'serial' })

let token = ''
let caseFileId = ''

async function login(page: Page) {
  await page.goto('/login')
  await page.getByLabel('E-posta').fill(account.email)
  await page.getByLabel('Şifre').fill(account.password)
  await page.getByRole('button', { name: 'Giriş Yap' }).click()
  await expect(page).toHaveURL(/\/arama/)
}

async function push(request: APIRequestContext, path: string, data: unknown) {
  const response = await request.post(`${API}/uyap/sync/${path}`, { data, headers: { Authorization: `Bearer ${token}` } })
  expect(response.ok(), `${path}: ${response.status()}`).toBeTruthy()
  return response.status() === 204 ? null : response.json()
}

test('pair a device from Ayarlar', async ({ page }) => {
  await page.goto('/register')
  await page.getByLabel('Kullanıcı adı').fill(account.username)
  await page.getByLabel('E-posta').fill(account.email)
  await page.getByLabel('Şifre').fill(account.password)
  await page.getByTestId('accept-terms').check()
  await page.getByRole('button', { name: 'Kayıt Ol' }).click()
  await expect(page).toHaveURL(/\/arama/)

  await page.getByRole('link', { name: 'Ayarlar' }).click()
  await page.getByPlaceholder(/Cihaz adı/).fill('Ofis Chrome')
  await page.getByRole('button', { name: 'Token Oluştur' }).click()

  const shown = page.locator('code')
  await expect(shown).toBeVisible()
  token = (await shown.textContent())!.trim()
  expect(token.length).toBeGreaterThan(20)
  await expect(page.getByText('Henüz senkronize edilmedi')).toBeVisible()
})

test('a synced dosya appears as a matter with its hearing as a task', async ({ page, request }) => {
  const synced = await push(request, 'case-files/', {
    dosyalar: [{ uyap_dosya_no: '2026/101', mahkeme: 'Ankara 2. İş Mahkemesi', dosya_turu: 'İşe İade' }],
  })
  caseFileId = synced.case_files['2026/101']
  await push(request, `case-files/${caseFileId}/parties/`, {
    parties: [{ rol: 'Davacı', ad: 'Ayşe Yılmaz' }, { rol: 'Davalı', ad: 'Örnek A.Ş.' }],
  })
  await push(request, `case-files/${caseFileId}/hearings/`, {
    hearings: [{ uyap_hearing_id: 'h1', hearing_date: '2027-03-10T10:30:00+03:00', note: 'Ön inceleme' }],
  })
  await push(request, `case-files/${caseFileId}/events/`, {
    events: [{ event_date: '2026-09-01T09:00:00+03:00', description: 'Dava açıldı' }],
  })
  await push(request, `case-files/${caseFileId}/documents/`, {
    documents: [{ uyap_evrak_id: 'e1', title: 'Dava Dilekçesi', full_text: 'Davacı işe iadesini talep etmiştir.' }],
  })

  await login(page)
  await page.locator('nav').getByRole('link', { name: 'Dosyalarım' }).click()
  const card = page.getByRole('link', { name: 'Ankara 2. İş Mahkemesi 2026/101' })
  await expect(card).toBeVisible()
  await card.click()

  await expect(page.getByText('Davacı: Ayşe Yılmaz')).toBeVisible()
  await expect(page.getByText('Dava açıldı')).toBeVisible()
  await expect(page.getByText('Dava Dilekçesi')).toBeVisible()
  await expect(page.getByText(/Duruşma — Ankara 2\. İş Mahkemesi 2026\/101 \(Ön inceleme\)/)).toBeVisible()

  await page.getByRole('link', { name: 'Görevler' }).click()
  const task = page.locator('div', { hasText: /^Duruşma — Ankara 2\. İş Mahkemesi/ }).first()
  await expect(task).toContainText('UYAP')
  await expect(task).toContainText('2027-03-10')
})

test('a rescheduled hearing moves the task and raises a notification', async ({ page, request }) => {
  await push(request, `case-files/${caseFileId}/hearings/`, {
    hearings: [{ uyap_hearing_id: 'h1', hearing_date: '2027-04-21T14:00:00+03:00', note: 'Ön inceleme' }],
  })

  await login(page)
  await expect(page.getByLabel('1 okunmamış bildirim')).toBeVisible()

  await page.getByRole('link', { name: 'Görevler' }).click()
  await expect(page.getByText('2027-04-21')).toBeVisible()
  await expect(page.getByText('2027-03-10')).toHaveCount(0) // moved, not duplicated

  await page.getByRole('link', { name: /Bildirimler/ }).click()
  const notification = page.getByRole('button', { name: /Duruşma tarihi değişti/ })
  await expect(notification).toContainText('21.04.2027 14:00')
  await notification.click()
  await expect(page).toHaveURL(/\/dosyalarim\/[0-9a-f-]{36}/) // straight to the matter
  await expect(page.getByLabel(/okunmamış bildirim/)).toHaveCount(0)
})

test('a new document in a synced file raises a notification', async ({ page, request }) => {
  await push(request, `case-files/${caseFileId}/documents/`, {
    documents: [
      { uyap_evrak_id: 'e1', title: 'Dava Dilekçesi' },
      { uyap_evrak_id: 'e2', title: 'Bilirkişi Raporu', full_text: 'Rapor içeriği.' },
    ],
  })
  await login(page)
  await page.getByRole('link', { name: /Bildirimler/ }).click()
  const notification = page.getByRole('button', { name: /Yeni evrak — Ankara 2\. İş Mahkemesi 2026\/101/ })
  await expect(notification).toContainText('Bilirkişi Raporu')
  await expect(notification).toContainText('● yeni')
})

test('the chat about a matter answers from its synced documents', async ({ page }) => {
  await login(page)
  await page.locator('nav').getByRole('link', { name: 'Dosyalarım' }).click()
  await page.getByRole('link', { name: 'Ankara 2. İş Mahkemesi 2026/101' }).click()
  await page.getByRole('button', { name: /Bu dosya hakkında soru sor/ }).click()
  await expect(page.getByText('Bu sohbet bu dosyanın senkronize evrakına odaklanmıştır.')).toBeVisible()

  await page.getByLabel('Sorunuz').fill('Davacı ne talep ediyor?')
  await page.getByRole('button', { name: 'Gönder' }).click()
  const answer = page.getByTestId('assistant-message').last()
  await expect(answer.getByText('Dava Dilekçesi')).toBeVisible() // listed as a source
})

test('a sync problem is shown in Ayarlar and clears when sync works again', async ({ page, request }) => {
  await push(request, 'status/', { error: 'UYAP evrak-service/dosya/getDosyaListByKriter isteği başarısız oldu (HTTP 500).' })

  await login(page)
  await page.getByRole('link', { name: 'Ayarlar' }).click()
  const device = page.getByRole('listitem').filter({ hasText: 'Ofis Chrome' })
  await expect(device.getByRole('alert')).toContainText('Senkronizasyon çalışmıyor')
  await expect(device.getByRole('alert')).toContainText('HTTP 500')
  await expect(device).toContainText('1 dosya')

  await push(request, 'case-files/', { dosyalar: [{ uyap_dosya_no: '2026/101', mahkeme: 'Ankara 2. İş Mahkemesi' }] })
  await page.reload()
  await expect(page.getByRole('listitem').filter({ hasText: 'Ofis Chrome' }).getByRole('alert')).toHaveCount(0)
})

test('the automatic matter can be merged into one kept by hand', async ({ page }) => {
  await login(page)
  await page.locator('nav').getByRole('link', { name: 'Dosyalarım' }).click()
  await page.getByRole('button', { name: '+ Yeni Dosya' }).click()
  await page.locator('form input').first().fill('Yılmaz — işe iade')
  await page.getByRole('button', { name: 'Oluştur' }).click()
  await expect(page.getByRole('link', { name: 'Yılmaz — işe iade' })).toBeVisible()

  await page.getByRole('link', { name: 'Ankara 2. İş Mahkemesi 2026/101' }).click()
  await page.getByLabel(/zaten bir dosyanız var mı/).selectOption({ label: 'Yılmaz — işe iade' })
  page.once('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: 'Birleştir' }).click()

  // Lands on the kept matter, which now carries the UYAP dosya and its task.
  await expect(page.getByRole('heading', { name: 'Yılmaz — işe iade' })).toBeVisible()
  await expect(page.getByText('UYAP Dosya Bilgisi')).toBeVisible()
  await expect(page.getByText(/Duruşma — Ankara 2\. İş Mahkemesi/)).toBeVisible()

  await page.locator('nav').getByRole('link', { name: 'Dosyalarım' }).click()
  await expect(page.getByRole('link', { name: 'Ankara 2. İş Mahkemesi 2026/101' })).toHaveCount(0)
})

test('revoking the device stops sync', async ({ page, request }) => {
  await login(page)
  await page.getByRole('link', { name: 'Ayarlar' }).click()
  await page.getByRole('listitem').filter({ hasText: 'Ofis Chrome' }).getByRole('button', { name: 'İptal et' }).click()
  await expect(page.getByText('Henüz bağlı cihaz yok.')).toBeVisible()

  const response = await request.post(`${API}/uyap/sync/case-files/`, {
    data: { dosyalar: [{ uyap_dosya_no: '2026/999' }] }, headers: { Authorization: `Bearer ${token}` },
  })
  expect([401, 403]).toContain(response.status())
})
