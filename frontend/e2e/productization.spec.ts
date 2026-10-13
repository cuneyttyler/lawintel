import { readdirSync, readFileSync } from 'node:fs'
import path from 'node:path'

import { expect, test, type Page } from '@playwright/test'

// Phase 7: the public site, e-mail verification, password reset and change,
// the monthly allowance, citation reports and account deletion.
//
// The e2e backend writes each e-mail to a file (settings/e2e.py), which is
// how these tests follow the links in them.
const MAIL_DIR = path.resolve(process.cwd(), '..', 'backend', '.cache', 'e2e-mail')

const suffix = Date.now().toString(36)
const account = { username: `p7-${suffix}`, email: `p7-${suffix}@example.com`, password: 'uzun-ve-guclu-bir-parola' }
const NEW_PASSWORD = 'yepyeni-uzun-bir-parola'
const NEWER_PASSWORD = 'bir-baska-uzun-parola'

test.describe.configure({ mode: 'serial' })

/** The path and query of the newest link of this kind e-mailed to the account. */
async function mailedLink(kind: 'eposta-dogrula' | 'sifre-sifirla'): Promise<string> {
  let found = ''
  await expect.poll(() => {
    const files = readdirSync(MAIL_DIR).sort()
    for (const name of files) {
      const text = readFileSync(path.join(MAIL_DIR, name), 'utf-8')
      if (!text.includes(account.email)) continue
      // Long lines may be folded with "=\n" (quoted-printable).
      const match = text.replace(/=\r?\n/g, '').replace(/=3D/g, '=').match(new RegExp(`https?://[^/\\s]+(/${kind}\\?\\S+)`))
      if (match) found = match[1]
    }
    return found
  }, { message: `no ${kind} e-mail for ${account.email}` }).not.toBe('')
  return found
}

async function login(page: Page, password: string) {
  await page.goto('/login')
  await page.getByLabel('E-posta').fill(account.email)
  await page.getByLabel('Şifre').fill(password)
  await page.getByRole('button', { name: 'Giriş Yap' }).click()
}

async function logout(page: Page) {
  await page.getByRole('button', { name: 'Çıkış' }).click()
  await expect(page).toHaveURL(/\/login/)
}

test('a visitor sees the public site and can use a calculator without an account', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Kararı bulun')

  // The page shows the app's own screens and the plans as the server defines them.
  await expect(page.getByRole('img', { name: /Karar Arama ekranı/ })).toBeVisible()
  await expect(page.locator('#plans')).toContainText('ayda 20')

  await page.getByRole('navigation', { name: 'Site' }).getByRole('link', { name: 'Planlar' }).click()
  await expect(page).toHaveURL(/\/fiyatlar/)
  await expect(page.getByTestId('plan-free')).toContainText('20 / ay')
  await expect(page.getByTestId('plan-enterprise')).toContainText('Sınırsız')

  await page.getByRole('navigation', { name: 'Site' }).getByRole('link', { name: 'Hesaplama Araçları' }).click()
  await page.getByRole('button', { name: 'İcra Harcı' }).click()
  await page.locator('input[type="number"]').first().fill('10000')
  await page.getByRole('button', { name: 'Hesapla' }).click()
  await expect(page.getByText(/455/).first()).toBeVisible()

  await page.getByRole('link', { name: 'KVKK Aydınlatma Metni' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('KVKK Aydınlatma Metni')
  await expect(page.getByRole('note')).toContainText('taslaktır')

  // The app itself still needs an account.
  await page.goto('/dosyalarim')
  await expect(page).toHaveURL(/\/login/)
})

test('registering needs the terms accepted, and the mailed link verifies the address', async ({ page }) => {
  await page.goto('/register')
  await page.getByLabel('Kullanıcı adı').fill(account.username)
  await page.getByLabel('E-posta').fill(account.email)
  await page.getByLabel('Şifre').fill(account.password)
  await page.getByRole('button', { name: 'Kayıt Ol' }).click()
  await expect(page).toHaveURL(/\/register/)   // the unticked box stops the form

  await page.getByTestId('accept-terms').check()
  await page.getByRole('button', { name: 'Kayıt Ol' }).click()
  await expect(page).toHaveURL(/\/arama/)

  await page.getByRole('link', { name: 'Ayarlar' }).click()
  await expect(page.getByTestId('verify-notice')).toBeVisible()

  await page.goto(await mailedLink('eposta-dogrula'))
  await expect(page.getByRole('status')).toContainText(`${account.email} adresi doğrulandı`)
  await page.getByRole('link', { name: 'Uygulamaya git' }).click()

  await page.getByRole('link', { name: 'Ayarlar' }).click()
  await expect(page.getByRole('heading', { name: 'Bu ayki kullanım' })).toBeVisible()
  await expect(page.getByTestId('verify-notice')).toHaveCount(0)
})

test('a made-up verification link is refused', async ({ page }) => {
  await page.goto('/eposta-dogrula?token=uydurma')
  await expect(page.getByRole('alert')).toContainText('geçersiz')
})

test('a question uses the monthly allowance, and its answer can be reported', async ({ page }) => {
  await login(page, account.password)
  await page.getByRole('link', { name: 'Ayarlar' }).click()
  await expect(page.getByTestId('usage-chat')).toContainText('0 / 20')

  await page.getByRole('link', { name: 'AI Sohbet' }).click()
  await page.getByLabel('Sorunuz').fill('Kiracı kira bedelini ödemezse ne olur?')
  await page.getByRole('button', { name: 'Gönder' }).click()
  const answer = page.getByTestId('assistant-message').last()
  await expect(answer.getByTestId('verification-ok')).toBeVisible()

  await answer.getByRole('button', { name: 'Hatalı atıf bildir' }).click()
  await answer.getByLabel('Neresi yanlış?').fill('1.1 numaralı atıf kaynakta böyle geçmiyor.')
  await answer.getByRole('button', { name: 'Gönder' }).click()
  await expect(answer.getByRole('status')).toContainText('Bildiriminiz alındı')

  // The report control is there for a reloaded answer too.
  await page.reload()
  await expect(page.getByTestId('assistant-message').last().getByRole('button', { name: 'Hatalı atıf bildir' })).toBeVisible()

  await page.getByRole('link', { name: 'Ayarlar' }).click()
  await expect(page.getByTestId('usage-chat')).toContainText('1 / 20')
})

test('a forgotten password is reset from the mailed link', async ({ page }) => {
  await page.goto('/login')
  await page.getByRole('link', { name: 'Şifremi unuttum' }).click()
  // The login page has an "E-posta" field too: wait for the new page before typing.
  await expect(page.getByRole('heading', { name: 'Şifremi unuttum' })).toBeVisible()
  await page.getByLabel('E-posta').fill(account.email)
  await page.getByRole('button', { name: 'Bağlantı gönder' }).click()
  await expect(page.getByRole('status')).toContainText('bağlantısı gönderildi')

  const link = await mailedLink('sifre-sifirla')
  await page.goto(link)
  await page.getByLabel('Yeni şifre').fill('12345')
  await page.getByRole('button', { name: 'Şifreyi değiştir' }).click()
  await expect(page.getByRole('alert')).toBeVisible()           // too weak: refused, with the reason

  await page.getByLabel('Yeni şifre').fill(NEW_PASSWORD)
  await page.getByRole('button', { name: 'Şifreyi değiştir' }).click()
  await expect(page.getByRole('status')).toContainText('Şifreniz değiştirildi')

  // The old password is dead, the new one works, and the link cannot be reused.
  await login(page, account.password)
  await expect(page.getByText('Giriş başarısız')).toBeVisible()
  await login(page, NEW_PASSWORD)
  await expect(page).toHaveURL(/\/arama/)
  await logout(page)
  await page.goto(link)
  await page.getByLabel('Yeni şifre').fill(NEWER_PASSWORD)
  await page.getByRole('button', { name: 'Şifreyi değiştir' }).click()
  await expect(page.getByRole('alert')).toContainText('geçersiz')
})

test('the password can be changed from Ayarlar without being signed out here', async ({ page }) => {
  await login(page, NEW_PASSWORD)
  await page.getByRole('link', { name: 'Ayarlar' }).click()

  await page.getByLabel('Mevcut şifre').fill('yanlis-sifre')
  await page.getByLabel('Yeni şifre').fill(NEWER_PASSWORD)
  await page.getByRole('button', { name: 'Şifreyi değiştir' }).click()
  await expect(page.getByRole('alert')).toContainText('Mevcut şifre hatalı')

  await page.getByLabel('Mevcut şifre').fill(NEW_PASSWORD)
  await page.getByLabel('Yeni şifre').fill(NEWER_PASSWORD)
  await page.getByRole('button', { name: 'Şifreyi değiştir' }).click()
  await expect(page.getByText('Şifreniz değiştirildi ✓')).toBeVisible()

  // Still signed in after a reload, on the tokens the change handed back.
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Ayarlar' })).toBeVisible()
  await logout(page)
  await login(page, NEWER_PASSWORD)
  await expect(page).toHaveURL(/\/arama/)
})

test('deleting the account needs the password and closes it for good', async ({ page }) => {
  await login(page, NEWER_PASSWORD)
  await page.getByRole('link', { name: 'Ayarlar' }).click()
  await page.getByRole('button', { name: 'Hesabımı silmek istiyorum' }).click()

  await page.getByLabel('Onaylamak için şifrenizi yazın').fill('yanlis-sifre')
  await page.getByRole('button', { name: 'Hesabı kalıcı olarak sil' }).click()
  await expect(page.getByRole('alert')).toContainText('Şifre hatalı')

  await page.getByLabel('Onaylamak için şifrenizi yazın').fill(NEWER_PASSWORD)
  await page.getByRole('button', { name: 'Hesabı kalıcı olarak sil' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Kararı bulun')

  await login(page, NEWER_PASSWORD)
  await expect(page.getByText('Giriş başarısız')).toBeVisible()
})
