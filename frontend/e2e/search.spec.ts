import { expect, test } from '@playwright/test'

// One account per run; the e2e database is rebuilt each time, the suffix
// only keeps a re-run against a still-running server from colliding.
const suffix = Date.now().toString(36)
const account = {
  username: `e2e-${suffix}`,
  email: `e2e-${suffix}@example.com`,
  password: 'uzun-ve-guclu-bir-parola',
}

test('register, search for a decision, open it and save it', async ({ page }) => {
  // An unauthenticated visit to the app is sent to the login page.
  await page.goto('/arama')
  await expect(page).toHaveURL(/\/login/)

  // Register.
  await page.getByRole('link', { name: 'Kayıt olun' }).click()
  await page.getByLabel('Kullanıcı adı').fill(account.username)
  await page.getByLabel('E-posta').fill(account.email)
  await page.getByLabel('Şifre').fill(account.password)
  await page.getByTestId('accept-terms').check()
  await page.getByRole('button', { name: 'Kayıt Ol' }).click()

  // Lands on Karar Arama, signed in, with the sample decisions listed.
  await expect(page).toHaveURL(/\/arama/)
  await expect(page.getByRole('heading', { name: 'Karar Arama' })).toBeVisible()
  await expect(page.getByText(account.email)).toBeVisible()
  await expect(page.getByText(/\d+ sonuç/)).toBeVisible()

  // Search.
  await page.getByPlaceholder('Karar içinde ara…').fill('kira')
  await page.getByRole('button', { name: 'Ara', exact: true }).click()
  const firstResult = page.getByRole('link', { name: /Kira Sözleşmesinin Feshi/ }).first()
  await expect(firstResult).toBeVisible()

  // Open the decision.
  await firstResult.click()
  await expect(page).toHaveURL(/\/karar\//)
  await expect(page.getByRole('heading', { level: 1, name: /Kira Sözleşmesinin Feshi/ })).toBeVisible()
  await expect(page.getByRole('link', { name: '← Karar aramasına dön' })).toBeVisible()

  // Save it to the library, with a note.
  await page.getByRole('button', { name: /Kütüphaneye ekle/ }).click()
  await page.getByLabel('Not', { exact: true }).fill('Tahliye için önemli')
  await page.getByRole('button', { name: 'Kaydet', exact: true }).click()
  await expect(page.getByRole('button', { name: '✓ Kaydedildi' })).toBeVisible()

  await page.getByRole('link', { name: 'Kütüphane' }).click()
  await expect(page.getByRole('link', { name: /Kira Sözleşmesinin Feshi/ })).toBeVisible()

  // The session survives a reload.
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Kütüphane' })).toBeVisible()
})

test('a legislation document links back to legislation search', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('E-posta').fill(account.email)
  await page.getByLabel('Şifre').fill(account.password)
  await page.getByRole('button', { name: 'Giriş Yap' }).click()
  await expect(page).toHaveURL(/\/arama/)

  await page.getByRole('link', { name: 'Mevzuat Arama' }).click()
  await expect(page.getByRole('heading', { name: 'Mevzuat Arama' })).toBeVisible()
  await page.locator('a[href^="/karar/"]').first().click()

  const back = page.getByRole('link', { name: '← Mevzuat aramasına dön' })
  await expect(back).toBeVisible()
  await back.click()
  await expect(page).toHaveURL(/\/mevzuat/)
})
