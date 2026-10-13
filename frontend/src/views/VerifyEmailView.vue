<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { verifyEmail } from '@/api/auth'
import { errorDetail } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const auth = useAuthStore()

const state = ref<'checking' | 'ok' | 'failed'>('checking')
const email = ref('')
const error = ref('')

onMounted(async () => {
  try {
    const result = await verifyEmail(String(route.query.token ?? ''))
    email.value = result.email
    // The link may be opened in a browser that is signed in to this account.
    if (auth.user && auth.user.email === result.email) auth.user.email_verified = true
    state.value = 'ok'
  } catch (err) {
    error.value = errorDetail(err, 'E-posta adresi doğrulanamadı.')
    state.value = 'failed'
  }
})
</script>

<template>
  <div class="flex min-h-screen items-center justify-center px-4" style="background: var(--color-bg)">
    <div
      class="w-full max-w-sm rounded-xl border p-8 text-center shadow-sm"
      style="background: var(--color-surface); border-color: var(--color-border)"
    >
      <h1 class="mb-4 text-xl font-semibold" style="color: var(--color-primary)">E-posta doğrulama</h1>

      <p v-if="state === 'checking'" class="text-sm" style="color: var(--color-text-muted)" role="status">Doğrulanıyor…</p>

      <div v-else-if="state === 'ok'" role="status">
        <p class="mb-4 text-sm">✓ <strong>{{ email }}</strong> adresi doğrulandı.</p>
        <router-link
          :to="auth.isAuthenticated ? '/arama' : '/login'" class="block rounded-lg py-2 text-sm font-medium"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
        >
          {{ auth.isAuthenticated ? 'Uygulamaya git' : 'Giriş yap' }}
        </router-link>
      </div>

      <div v-else role="alert">
        <p class="mb-4 text-sm" style="color: var(--color-danger)">{{ error }}</p>
        <router-link :to="auth.isAuthenticated ? '/ayarlar' : '/login'" class="text-sm underline" style="color: var(--color-primary)">
          {{ auth.isAuthenticated ? 'Ayarlar sayfasına git' : 'Giriş yap' }}
        </router-link>
      </div>
    </div>
  </div>
</template>
