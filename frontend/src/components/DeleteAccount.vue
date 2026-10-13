<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'

import { deleteAccount } from '@/api/auth'
import { errorDetail } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

const open = ref(false)
const password = ref('')
const deleting = ref(false)
const error = ref('')

async function remove() {
  deleting.value = true
  error.value = ''
  try {
    await deleteAccount(password.value)
    auth.logout()
    router.replace('/')
  } catch (err) {
    error.value = errorDetail(err, 'Hesap silinemedi.')
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <section class="mt-6 rounded-xl border p-5" style="border-color: var(--color-danger); background: var(--color-surface)">
    <h2 class="mb-1 text-sm font-semibold">Hesabı sil</h2>
    <p class="mb-3 text-xs" style="color: var(--color-text-muted)">
      Hesabınızla birlikte dosyalarınız, kütüphaneniz, görevleriniz, sohbetleriniz, dilekçe taslaklarınız,
      yüklediğiniz belgeler ve UYAP bağlantınız kalıcı olarak silinir. Bu işlem geri alınamaz.
    </p>
    <button
      v-if="!open" class="rounded-lg border px-3 py-1.5 text-sm"
      style="border-color: var(--color-danger); color: var(--color-danger)" @click="open = true"
    >
      Hesabımı silmek istiyorum
    </button>
    <form v-else class="space-y-3" @submit.prevent="remove">
      <div>
        <label for="delete-password" class="mb-1 block text-xs font-medium">Onaylamak için şifrenizi yazın</label>
        <input
          id="delete-password" v-model="password" type="password" required autocomplete="current-password"
          class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-bg)"
        />
      </div>
      <p v-if="error" class="text-sm" style="color: var(--color-danger)" role="alert">{{ error }}</p>
      <button
        type="submit" :disabled="deleting" class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60"
        style="background: var(--color-danger); color: white"
      >
        {{ deleting ? 'Siliniyor…' : 'Hesabı kalıcı olarak sil' }}
      </button>
      <button type="button" class="ml-3 text-sm" style="color: var(--color-text-muted)" @click="open = false">Vazgeç</button>
    </form>
  </section>
</template>
