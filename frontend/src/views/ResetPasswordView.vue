<script setup lang="ts">
import { ref } from 'vue'
import { useRoute } from 'vue-router'

import { confirmPasswordReset } from '@/api/auth'
import { errorDetail } from '@/api/client'

const route = useRoute()
const uid = String(route.query.uid ?? '')
const token = String(route.query.token ?? '')

const password = ref('')
const saving = ref(false)
const done = ref(false)
const error = ref('')

async function onSubmit() {
  saving.value = true
  error.value = ''
  try {
    await confirmPasswordReset(uid, token, password.value)
    done.value = true
  } catch (err) {
    error.value = errorDetail(err, 'Şifre değiştirilemedi. Yeniden deneyin.')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="flex min-h-screen items-center justify-center px-4" style="background: var(--color-bg)">
    <div
      class="w-full max-w-sm rounded-xl border p-8 shadow-sm"
      style="background: var(--color-surface); border-color: var(--color-border)"
    >
      <h1 class="mb-4 text-center text-xl font-semibold" style="color: var(--color-primary)">Yeni şifre belirle</h1>

      <div v-if="done" role="status" class="text-sm">
        <p class="mb-4">Şifreniz değiştirildi. Diğer cihazlardaki oturumlarınız kapatıldı.</p>
        <router-link
          to="/login" class="block rounded-lg py-2 text-center font-medium"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
        >
          Giriş yap
        </router-link>
      </div>

      <p v-else-if="!uid || !token" class="text-sm" style="color: var(--color-danger)" role="alert">
        Bu bağlantı eksik. E-postadaki bağlantının tamamını açın ya da
        <router-link to="/sifremi-unuttum" class="underline">yeni bir bağlantı isteyin</router-link>.
      </p>

      <form v-else class="space-y-4" @submit.prevent="onSubmit">
        <div>
          <label for="reset-password" class="mb-1 block text-sm font-medium">Yeni şifre</label>
          <input
            id="reset-password" v-model="password" type="password" required autocomplete="new-password"
            class="w-full rounded-lg border px-3 py-2 outline-none focus:ring-2"
            style="border-color: var(--color-border); background: var(--color-bg)"
          />
        </div>
        <p v-if="error" class="text-sm" style="color: var(--color-danger)" role="alert">
          {{ error }}
          <router-link to="/sifremi-unuttum" class="underline">Yeni bağlantı iste</router-link>
        </p>
        <button
          type="submit" :disabled="saving"
          class="w-full rounded-lg py-2 font-medium disabled:opacity-60"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
        >
          {{ saving ? 'Kaydediliyor…' : 'Şifreyi değiştir' }}
        </button>
      </form>
    </div>
  </div>
</template>
