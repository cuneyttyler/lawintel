<script setup lang="ts">
import { onMounted, ref } from 'vue'

import * as authApi from '@/api/auth'
import { errorDetail, setTokens } from '@/api/client'
import type { Usage } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()

// --- e-mail verification ---
const resendState = ref<'idle' | 'sending' | 'sent' | 'failed'>('idle')
const resendError = ref('')

async function resend() {
  resendState.value = 'sending'
  try {
    await authApi.resendVerification()
    resendState.value = 'sent'
  } catch (err) {
    resendError.value = errorDetail(err, 'E-posta gönderilemedi.')
    resendState.value = 'failed'
  }
}

// --- this month's allowance ---
const usage = ref<Usage | null>(null)

function formatDate(iso: string) {
  return new Date(iso).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' })
}

// --- password ---
const currentPassword = ref('')
const newPassword = ref('')
const changing = ref(false)
const changed = ref(false)
const passwordError = ref('')

async function changePassword() {
  changing.value = true
  changed.value = false
  passwordError.value = ''
  try {
    // Every earlier token dies with the old password; the reply carries new ones.
    const tokens = await authApi.changePassword(currentPassword.value, newPassword.value)
    setTokens(tokens.access, tokens.refresh)
    currentPassword.value = ''
    newPassword.value = ''
    changed.value = true
  } catch (err) {
    passwordError.value = errorDetail(err, 'Şifre değiştirilemedi.')
  } finally {
    changing.value = false
  }
}

onMounted(async () => {
  try {
    usage.value = await authApi.fetchUsage()
  } catch {
    usage.value = null
  }
})
</script>

<template>
  <section
    v-if="auth.user && !auth.user.email_verified"
    class="mb-6 rounded-xl border p-5" style="border-color: #a15c00; background: var(--color-surface)"
    data-testid="verify-notice"
  >
    <h2 class="mb-1 text-sm font-semibold">E-posta adresiniz doğrulanmadı</h2>
    <p class="mb-3 text-xs" style="color: var(--color-text-muted)">
      Kayıt olurken <strong>{{ auth.user.email }}</strong> adresine bir doğrulama bağlantısı gönderdik. Şifrenizi
      unutursanız hesabınıza bu adres üzerinden ulaşırsınız.
    </p>
    <p v-if="resendState === 'sent'" class="text-sm" style="color: var(--color-accent)" role="status">
      Bağlantı yeniden gönderildi ✓
    </p>
    <button
      v-else :disabled="resendState === 'sending'"
      class="rounded-lg border px-3 py-1.5 text-sm disabled:opacity-60" style="border-color: var(--color-border)"
      @click="resend"
    >
      {{ resendState === 'sending' ? 'Gönderiliyor…' : 'Bağlantıyı yeniden gönder' }}
    </button>
    <p v-if="resendState === 'failed'" class="mt-2 text-xs" style="color: var(--color-danger)" role="alert">{{ resendError }}</p>
  </section>

  <section
    v-if="usage" class="mb-6 rounded-xl border p-5"
    style="border-color: var(--color-border); background: var(--color-surface)" data-testid="usage"
  >
    <h2 class="mb-1 text-sm font-semibold">Kullanım</h2>
    <p class="mb-3 text-xs" style="color: var(--color-text-muted)">
      Günlük haklar her gece, aylık haklar {{ formatDate(usage.renews_on) }} tarihinde yenilenir.
      <router-link to="/fiyatlar" class="underline" style="color: var(--color-primary)">Planları karşılaştır</router-link>
    </p>
    <ul class="space-y-3 text-sm">
      <li v-for="item in usage.items" :key="item.kind" :data-testid="`usage-${item.kind}`">
        <div class="mb-1 flex justify-between gap-3">
          <span>
            {{ item.label }}
            <span v-if="item.period === 'daily'" class="text-xs" style="color: var(--color-text-muted)">(günlük)</span>
          </span>
          <span class="shrink-0" :style="item.limit !== null && item.limit > 0 && item.used >= item.limit ? 'color: var(--color-danger)' : ''">
            {{ item.limit === null ? `${item.used} · sınırsız` : item.limit === 0 ? 'Abonelere özel' : `${item.used} / ${item.limit}` }}
          </span>
        </div>
        <div
          v-if="item.limit !== null && item.limit > 0" class="h-1.5 overflow-hidden rounded-full" style="background: var(--color-border)"
          role="progressbar" :aria-label="item.label" aria-valuemin="0" :aria-valuemax="item.limit" :aria-valuenow="item.used"
        >
          <div
            class="h-full rounded-full"
            :style="`width: ${item.limit ? Math.min(100, (item.used / item.limit) * 100) : 100}%; background: ${
              item.used >= item.limit ? 'var(--color-danger)' : 'var(--color-primary)'}`"
          />
        </div>
      </li>
    </ul>
  </section>

  <section class="mb-6 rounded-xl border p-5" style="border-color: var(--color-border); background: var(--color-surface)">
    <h2 class="mb-1 text-sm font-semibold">Şifre değiştir</h2>
    <p class="mb-3 text-xs" style="color: var(--color-text-muted)">
      Şifrenizi değiştirdiğinizde diğer cihaz ve tarayıcılardaki oturumlarınız kapanır.
    </p>
    <form class="space-y-3" @submit.prevent="changePassword">
      <div>
        <label for="current-password" class="mb-1 block text-xs font-medium">Mevcut şifre</label>
        <input
          id="current-password" v-model="currentPassword" type="password" required autocomplete="current-password"
          class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-bg)"
        />
      </div>
      <div>
        <label for="new-password" class="mb-1 block text-xs font-medium">Yeni şifre</label>
        <input
          id="new-password" v-model="newPassword" type="password" required autocomplete="new-password"
          class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-bg)"
        />
      </div>
      <p v-if="passwordError" class="text-sm" style="color: var(--color-danger)" role="alert">{{ passwordError }}</p>
      <button
        type="submit" :disabled="changing"
        class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60"
        style="background: var(--color-primary); color: var(--color-primary-contrast)"
      >
        {{ changing ? 'Değiştiriliyor…' : 'Şifreyi değiştir' }}
      </button>
      <span v-if="changed" class="ml-3 text-sm" style="color: var(--color-accent)" role="status">Şifreniz değiştirildi ✓</span>
    </form>
  </section>
</template>
