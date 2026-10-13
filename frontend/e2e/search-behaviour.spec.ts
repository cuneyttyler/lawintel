import { expect, test } from '@playwright/test'

// Live search and embeddings are switched off in the e2e backend, so these
// cover the local side of search: matching, notices, paging controls and
// where the "also search live" action is offered.
const staff = { email: 'staff@example.com', password: 'e2e-staff-parola-123' }

test.beforeEach(async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('E-posta').fill(staff.email)
  await page.getByLabel('Şifre').fill(staff.password)
  await page.getByRole('button', { name: 'Giriş Yap' }).click()
  await expect(page).toHaveURL(/\/arama/)
})

async function searchFor(page: import('@playwright/test').Page, text: string) {
  await page.getByLabel('Karar içinde ara').fill(text)
  await page.getByRole('button', { name: 'Ara', exact: true }).click()
}

test('a query typed without Turkish characters finds the same decisions', async ({ page }) => {
  await searchFor(page, 'sözleşmesinin feshi')
  const withAccents = page.getByRole('link', { name: /Kira Sözleşmesinin Feshi/ })
  await expect(withAccents.first()).toBeVisible()

  await searchFor(page, 'sozlesmesinin feshi')
  await expect(page.getByRole('link', { name: /Kira Sözleşmesinin Feshi/ }).first()).toBeVisible()
})

test('a differently inflected word still matches', async ({ page }) => {
  await searchFor(page, 'sözleşmeler')
  await expect(page.getByRole('link', { name: /Sözleşmesinin/ }).first()).toBeVisible()
})

test('a query matching nothing says so and offers nothing misleading', async ({ page }) => {
  await searchFor(page, 'zzzyokboylebirkelime')
  await expect(page.getByText(/Sonuç bulunamadı/)).toBeVisible()
  // Live search is off in this environment, so the page offers to try it
  // rather than claiming it was already searched.
  await expect(page.getByText('Veritabanımızda ve canlı kaynaklarda arandı.')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Canlı kaynaklarda da ara' })).toBeVisible()
})

test('a partial match is labelled as the closest match, not an exact one', async ({ page }) => {
  await searchFor(page, 'kira zzzyokboylebirkelime')
  await expect(page.getByText(/tüm kelimeleri içeren bir belge yok/)).toBeVisible()
  await expect(page.getByRole('link', { name: /Kira/ }).first()).toBeVisible()
})

test('results offer a live search only when there is a query to send', async ({ page }) => {
  // The opening page is a plain listing: nothing to ask the live sites for.
  await expect(page.getByText(/\d+ sonuç/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Canlı kaynaklarda da ara' })).toHaveCount(0)

  await searchFor(page, 'kira')
  await expect(page.getByRole('button', { name: 'Canlı kaynaklarda da ara' })).toBeVisible()
})

test('a quoted phrase must appear as written', async ({ page }) => {
  await searchFor(page, '"kira bedelini"')
  await expect(page.getByText(/\d+ sonuç/)).toBeVisible()
  await searchFor(page, '"bedelini kira"')
  await expect(page.getByText(/Sonuç bulunamadı/)).toBeVisible()
})

test('changing the sort order re-runs the search', async ({ page }) => {
  await searchFor(page, 'kira')
  await expect(page.getByText(/\d+ sonuç/)).toBeVisible()
  await page.getByRole('button', { name: 'En yeni' }).click()
  await expect(page.getByText(/\d+ sonuç/)).toBeVisible()
  await expect(page.locator('a[href^="/karar/"]').first()).toBeVisible()
})

test('legislation search works the same way on its own page', async ({ page }) => {
  await page.getByRole('link', { name: 'Mevzuat Arama' }).click()
  await page.getByPlaceholder('Mevzuat içinde ara…').fill('kiraci temerrut')
  await page.getByRole('button', { name: 'Ara', exact: true }).click()
  await expect(page.getByRole('link', { name: /Kiracının Temerrüdü/ })).toBeVisible()
})
