<script setup lang="ts">
import { ref } from 'vue'

import { requestPasswordReset } from '@/api/auth'
import { errorDetail } from '@/api/client'

const email = ref('')
const sending = ref(false)
const sent = ref(false)
const error = ref('')

async function onSubmit() {
  sending.value = true
  error.value = ''
  try {
    await requestPasswordReset(email.value.trim())
    sent.value = true
  } catch (err) {
    error.value = errorDetail(err, 'İstek gönderilemedi. Yeniden deneyin.')
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <div class="flex min-h-screen items-center justify-center px-4" style="background: var(--color-bg)">
    <div
      class="w-full max-w-sm rounded-xl border p-8 shadow-sm"
      style="background: var(--color-surface); border-color: var(--color-border)"
    >
      <h1 class="mb-2 text-center text-xl font-semibold" style="color: var(--color-primary)">Şifremi unuttum</h1>

      <div v-if="sent" role="status">
        <p class="text-sm">
          <strong>{{ email }}</strong> adresine kayıtlı bir hesap varsa, şifre sıfırlama bağlantısı gönderildi.
          Gelen kutunuzu ve istenmeyen e-posta klasörünü kontrol edin.
        </p>
      </div>

      <form v-else class="space-y-4" @submit.prevent="onSubmit">
        <p class="text-sm" style="color: var(--color-text-muted)">
          Hesabınızın e-posta adresini yazın; size yeni şifre belirleyebileceğiniz bir bağlantı gönderelim.
        </p>
        <div>
          <label for="forgot-email" class="mb-1 block text-sm font-medium">E-posta</label>
          <input
            id="forgot-email" v-model="email" type="email" required autocomplete="email"
            class="w-full rounded-lg border px-3 py-2 outline-none focus:ring-2"
            style="border-color: var(--color-border); background: var(--color-bg)"
          />
        </div>
        <p v-if="error" class="text-sm" style="color: var(--color-danger)" role="alert">{{ error }}</p>
        <button
          type="submit" :disabled="sending"
          class="w-full rounded-lg py-2 font-medium disabled:opacity-60"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
        >
          {{ sending ? 'Gönderiliyor…' : 'Bağlantı gönder' }}
        </button>
      </form>

      <p class="mt-6 text-center text-sm">
        <router-link to="/login" style="color: var(--color-primary)">← Girişe dön</router-link>
      </p>
    </div>
  </div>
</template>
