<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const email = ref('')
const username = ref('')
const password = ref('')
const acceptTerms = ref(false)
const auth = useAuthStore()
const router = useRouter()

async function onSubmit() {
  const ok = await auth.register({
    email: email.value, username: username.value, password: password.value, accept_terms: acceptTerms.value,
  })
  if (ok) router.push('/')
}
</script>

<template>
  <div class="min-h-screen flex items-center justify-center px-4" style="background: var(--color-bg)">
    <div
      class="w-full max-w-sm rounded-xl border p-8 shadow-sm"
      style="background: var(--color-surface); border-color: var(--color-border)"
    >
      <div class="mb-6 text-center">
        <div class="text-2xl font-semibold" style="color: var(--color-primary)">Hukuk Asistanı</div>
        <p class="mt-1 text-sm" style="color: var(--color-text-muted)">Ücretsiz hesap oluşturun</p>
      </div>

      <form class="space-y-4" @submit.prevent="onSubmit">
        <div>
          <label for="register-username" class="mb-1 block text-sm font-medium">Kullanıcı adı</label>
          <input
            id="register-username"
            v-model="username"
            required
            class="w-full rounded-lg border px-3 py-2 outline-none focus:ring-2"
            style="border-color: var(--color-border); background: var(--color-bg)"
          />
        </div>
        <div>
          <label for="register-email" class="mb-1 block text-sm font-medium">E-posta</label>
          <input
            id="register-email"
            v-model="email"
            type="email"
            required
            autocomplete="email"
            class="w-full rounded-lg border px-3 py-2 outline-none focus:ring-2"
            style="border-color: var(--color-border); background: var(--color-bg)"
          />
        </div>
        <div>
          <label for="register-password" class="mb-1 block text-sm font-medium">Şifre</label>
          <input
            id="register-password"
            v-model="password"
            type="password"
            required
            autocomplete="new-password"
            class="w-full rounded-lg border px-3 py-2 outline-none focus:ring-2"
            style="border-color: var(--color-border); background: var(--color-bg)"
          />
        </div>

        <label class="flex items-start gap-2 text-xs" style="color: var(--color-text-muted)">
          <input v-model="acceptTerms" type="checkbox" required class="mt-0.5" data-testid="accept-terms" />
          <span>
            <router-link to="/kosullar" target="_blank" class="underline">Kullanım Koşulları</router-link>'nı kabul ediyorum;
            <router-link to="/kvkk" target="_blank" class="underline">KVKK Aydınlatma Metni</router-link>'ni okudum.
          </span>
        </label>

        <p v-if="auth.error" class="text-sm" style="color: var(--color-danger)">{{ auth.error }}</p>

        <button
          type="submit"
          :disabled="auth.loading"
          class="w-full rounded-lg py-2 font-medium transition-opacity disabled:opacity-60"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
        >
          {{ auth.loading ? 'Kayıt olunuyor…' : 'Kayıt Ol' }}
        </button>
      </form>

      <p class="mt-6 text-center text-sm" style="color: var(--color-text-muted)">
        Zaten hesabınız var mı?
        <router-link to="/login" class="font-medium" style="color: var(--color-primary)">Giriş yapın</router-link>
      </p>
    </div>
  </div>
</template>
