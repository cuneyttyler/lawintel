<script setup lang="ts">
import { onMounted, ref } from 'vue'

import * as adminAI from '@/api/adminAI'
import type { AIProvider, AIProviderConfig } from '@/api/adminAI'

const providers = ref<AIProvider[]>([])
const currentConfig = ref<AIProviderConfig | null>(null)

const provider = ref('')
const apiKey = ref('')
const model = ref('')
const showKey = ref(false)

const models = ref<string[]>([])
const loadingModels = ref(false)
const modelsError = ref('')

const saving = ref(false)
const saveError = ref('')
const saveSuccess = ref(false)

async function loadInitial() {
  providers.value = await adminAI.listProviders()
  currentConfig.value = await adminAI.getActiveConfig()
  if (currentConfig.value) {
    provider.value = currentConfig.value.provider
    model.value = currentConfig.value.model
  } else if (providers.value.length) {
    provider.value = providers.value[0].value
  }
}

async function fetchModels() {
  if (!provider.value || !apiKey.value) return
  loadingModels.value = true
  modelsError.value = ''
  models.value = []
  try {
    models.value = await adminAI.listModels(provider.value, apiKey.value)
    if (models.value.length && !models.value.includes(model.value)) {
      model.value = models.value[0]
    }
  } catch (err) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    modelsError.value = detail || 'Model listesi alınamadı.'
  } finally {
    loadingModels.value = false
  }
}

async function save() {
  if (!provider.value || !model.value || !apiKey.value) {
    saveError.value = 'Sağlayıcı, model ve API anahtarı gereklidir.'
    return
  }
  saving.value = true
  saveError.value = ''
  saveSuccess.value = false
  try {
    currentConfig.value = await adminAI.saveConfig(provider.value, model.value, apiKey.value)
    saveSuccess.value = true
    apiKey.value = ''
    models.value = []
  } catch (err) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    saveError.value = detail || 'Kaydedilemedi.'
  } finally {
    saving.value = false
  }
}

onMounted(loadInitial)
</script>

<template>
  <div class="max-w-2xl">
    <p class="mb-6 text-sm" style="color: var(--color-text-muted)">
      AI Sohbet'in yanıt üretmek için hangi sağlayıcıyı, modeli ve API anahtarını kullanacağını buradan
      belirleyin.
    </p>

    <div
      v-if="currentConfig"
      class="mb-6 rounded-lg border px-4 py-3 text-sm"
      style="border-color: var(--color-border); background: var(--color-surface)"
    >
      <p class="font-medium">Şu anda aktif:</p>
      <p style="color: var(--color-text-muted)">
        {{ currentConfig.provider_display }} — {{ currentConfig.model }} — Anahtar: {{ currentConfig.key_hint }}
      </p>
    </div>
    <div
      v-else
      class="mb-6 rounded-lg border px-4 py-3 text-sm"
      style="border-color: var(--color-border); background: var(--color-bg); color: var(--color-text-muted)"
    >
      Henüz bir AI sağlayıcı yapılandırılmamış. AI Sohbet, ortam değişkeni olarak ayarlanmış bir Anthropic
      anahtarı varsa onu kullanmaya devam eder; yoksa devre dışı kalır.
    </div>

    <form class="space-y-4" @submit.prevent="save">
      <div>
        <label class="mb-1 block text-sm font-medium">Sağlayıcı</label>
        <select
          v-model="provider"
          class="w-full rounded-lg border px-3 py-2"
          style="border-color: var(--color-border); background: var(--color-surface)"
          @change="models = []; model = ''"
        >
          <option v-for="p in providers" :key="p.value" :value="p.value">{{ p.label }}</option>
        </select>
      </div>

      <div>
        <label class="mb-1 block text-sm font-medium">API Anahtarı</label>
        <div class="flex gap-2">
          <input
            v-model="apiKey"
            :type="showKey ? 'text' : 'password'"
            placeholder="sk-..."
            autocomplete="off"
            class="flex-1 rounded-lg border px-3 py-2"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
          <button
            type="button"
            class="rounded-lg border px-3 py-2 text-sm"
            style="border-color: var(--color-border); background: var(--color-surface)"
            @click="showKey = !showKey"
          >
            {{ showKey ? 'Gizle' : 'Göster' }}
          </button>
        </div>
        <p class="mt-1 text-xs" style="color: var(--color-text-muted)">
          Sunucuda şifrelenmiş olarak saklanır, hiçbir zaman tekrar düz metin olarak gösterilmez.
        </p>
      </div>

      <div>
        <button
          type="button"
          class="rounded-lg border px-4 py-2 text-sm font-medium disabled:opacity-50"
          style="border-color: var(--color-border); background: var(--color-surface)"
          :disabled="!provider || !apiKey || loadingModels"
          @click="fetchModels"
        >
          {{ loadingModels ? 'Modeller getiriliyor…' : 'Modelleri Getir' }}
        </button>
        <p v-if="modelsError" class="mt-2 text-xs" style="color: #b3261e">{{ modelsError }}</p>
      </div>

      <div v-if="models.length">
        <label class="mb-1 block text-sm font-medium">Model</label>
        <select
          v-model="model"
          class="w-full rounded-lg border px-3 py-2"
          style="border-color: var(--color-border); background: var(--color-surface)"
        >
          <option v-for="m in models" :key="m" :value="m">{{ m }}</option>
        </select>
      </div>
      <div v-else-if="model">
        <label class="mb-1 block text-sm font-medium">Model</label>
        <input
          v-model="model"
          type="text"
          placeholder="Model adı (Modelleri Getir ile listeden seçebilirsiniz)"
          class="w-full rounded-lg border px-3 py-2"
          style="border-color: var(--color-border); background: var(--color-surface)"
        />
      </div>

      <button
        type="submit"
        class="rounded-lg px-5 py-2.5 font-medium disabled:opacity-50"
        style="background: var(--color-primary); color: var(--color-primary-contrast)"
        :disabled="saving"
      >
        {{ saving ? 'Kaydediliyor…' : 'Kaydet ve Etkinleştir' }}
      </button>
      <p v-if="saveError" class="text-xs" style="color: #b3261e">{{ saveError }}</p>
      <p v-if="saveSuccess" class="text-xs" style="color: #0d7a5f">Kaydedildi ve etkinleştirildi.</p>
    </form>
  </div>
</template>
