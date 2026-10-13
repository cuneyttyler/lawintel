<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { updateMe } from '@/api/auth'
import * as uyapApi from '@/api/uyap'
import type { UyapBridgeDevice } from '@/api/types'
import AccountSettings from '@/components/AccountSettings.vue'
import DeleteAccount from '@/components/DeleteAccount.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const mode = ref(auth.user?.default_response_mode ?? 'plain')
const saving = ref(false)
const saved = ref(false)

const tierLabel: Record<string, string> = { free: 'Ücretsiz', pro: 'Pro', enterprise: 'Kurumsal' }

async function save() {
  saving.value = true
  saved.value = false
  try {
    const updated = await updateMe({ default_response_mode: mode.value })
    if (auth.user) auth.user.default_response_mode = updated.default_response_mode
    saved.value = true
  } finally {
    saving.value = false
  }
}

// --- UYAP bridge devices ---
const devices = ref<UyapBridgeDevice[]>([])
const newDeviceName = ref('')
const creatingDevice = ref(false)
const newToken = ref<string | null>(null)

async function loadDevices() {
  devices.value = await uyapApi.listDevices()
}

async function createDevice() {
  creatingDevice.value = true
  try {
    const device = await uyapApi.createDevice(newDeviceName.value.trim() || 'Yeni Cihaz')
    newToken.value = device.token
    devices.value.unshift(device)
    newDeviceName.value = ''
  } finally {
    creatingDevice.value = false
  }
}

async function revoke(id: string) {
  await uyapApi.revokeDevice(id)
  devices.value = devices.value.filter((d) => d.id !== id)
}

onMounted(loadDevices)
</script>

<template>
  <div class="mx-auto max-w-2xl px-4 py-8 sm:px-6">
    <h1 class="mb-6 text-2xl font-semibold">Ayarlar</h1>

    <section class="mb-6 rounded-xl border p-5" style="border-color: var(--color-border); background: var(--color-surface)">
      <h2 class="mb-3 text-sm font-semibold">Hesap</h2>
      <dl class="space-y-2 text-sm">
        <div class="flex justify-between">
          <dt style="color: var(--color-text-muted)">E-posta</dt>
          <dd>{{ auth.user?.email }}</dd>
        </div>
        <div class="flex justify-between">
          <dt style="color: var(--color-text-muted)">Plan</dt>
          <dd>{{ auth.user ? tierLabel[auth.user.tier] : '' }}</dd>
        </div>
      </dl>
    </section>

    <AccountSettings />

    <section class="mb-6 rounded-xl border p-5" style="border-color: var(--color-border); background: var(--color-surface)">
      <h2 class="mb-1 text-sm font-semibold">AI Sohbet — varsayılan yanıt modu</h2>
      <p class="mb-3 text-xs" style="color: var(--color-text-muted)">
        Sade dil: hukuk terminolojisine aşina olmayanlar için kısa, net cevaplar. Hukukçu modu: tam atıflı,
        teknik dille cevaplar.
      </p>
      <div class="mb-4 flex gap-3 text-sm">
        <label class="flex items-center gap-2">
          <input v-model="mode" type="radio" value="plain" />
          Sade dil
        </label>
        <label class="flex items-center gap-2">
          <input v-model="mode" type="radio" value="professional" />
          Hukukçu modu
        </label>
      </div>
      <button
        :disabled="saving"
        class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60"
        style="background: var(--color-primary); color: var(--color-primary-contrast)"
        @click="save"
      >
        {{ saving ? 'Kaydediliyor…' : 'Kaydet' }}
      </button>
      <span v-if="saved" class="ml-3 text-sm" style="color: var(--color-accent)">Kaydedildi ✓</span>
    </section>

    <section class="rounded-xl border p-5" style="border-color: var(--color-border); background: var(--color-surface)">
      <h2 class="mb-1 text-sm font-semibold">UYAP Bağlantısı</h2>
      <p class="mb-3 text-xs" style="color: var(--color-text-muted)">
        Bir cihaz token'ı oluşturup tarayıcı eklentisine yapıştırın. Eklenti yalnızca UYAP Avukat Portal'da
        zaten görüntülediğiniz sayfaları okur; e-imzanıza erişmez, UYAP'a hiçbir şey yazmaz. Token'ı istediğiniz
        an buradan iptal edebilirsiniz.
      </p>

      <div v-if="newToken" class="mb-4 rounded-lg border p-3 text-sm" style="border-color: var(--color-accent); background: var(--color-bg)">
        <p class="mb-1 font-medium">Yeni token (yalnızca bir kez gösterilir):</p>
        <code class="block break-all rounded bg-black/5 px-2 py-1 text-xs">{{ newToken }}</code>
        <button class="mt-2 text-xs" style="color: var(--color-primary)" @click="newToken = null">Kapat</button>
      </div>

      <div class="mb-3 flex gap-2">
        <input
          v-model="newDeviceName"
          placeholder="Cihaz adı (örn. Ofis Chrome)"
          class="flex-1 rounded-lg border px-3 py-2 text-sm"
          style="border-color: var(--color-border); background: var(--color-bg)"
        />
        <button
          :disabled="creatingDevice"
          class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
          @click="createDevice"
        >
          Token Oluştur
        </button>
      </div>

      <p v-if="devices.length === 0" class="text-sm" style="color: var(--color-text-muted)">Henüz bağlı cihaz yok.</p>
      <ul v-else class="space-y-2">
        <li
          v-for="d in devices"
          :key="d.id"
          class="flex items-center justify-between rounded-lg border px-3 py-2 text-sm"
          style="border-color: var(--color-border)"
        >
          <div class="min-w-0">
            <div class="font-medium">{{ d.name }}</div>
            <div class="text-xs" style="color: var(--color-text-muted)">
              <template v-if="d.last_success_at">
                Son başarılı senkron: {{ new Date(d.last_success_at).toLocaleString('tr-TR') }} ·
                {{ d.synced_case_files }} dosya
              </template>
              <template v-else>Henüz senkronize edilmedi</template>
            </div>
            <div v-if="d.last_error" class="mt-1 text-xs" style="color: var(--color-danger)" role="alert">
              ⚠️ Senkronizasyon çalışmıyor
              <template v-if="d.last_error_at">({{ new Date(d.last_error_at).toLocaleString('tr-TR') }})</template>:
              {{ d.last_error }}
            </div>
          </div>
          <button class="text-xs" style="color: var(--color-danger)" @click="revoke(d.id)">İptal et</button>
        </li>
      </ul>
    </section>

    <DeleteAccount />
  </div>
</template>
