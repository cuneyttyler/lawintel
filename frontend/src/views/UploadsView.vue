<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import * as practiceApi from '@/api/practice'
import type { Upload } from '@/api/types'

const router = useRouter()

const uploads = ref<Upload[]>([])
const loading = ref(true)
const uploading = ref(false)
const error = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

const STATUS_NOTE: Record<Upload['text_status'], string> = {
  ok: '',
  empty: 'Metin bulunamadı (taranmış belge olabilir)',
  failed: 'Dosya okunamadı',
}

async function load() {
  loading.value = true
  try {
    uploads.value = await practiceApi.listUploads()
  } finally {
    loading.value = false
  }
}

async function onFile(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  uploading.value = true
  error.value = ''
  try {
    const created = await practiceApi.uploadDocument(file)
    router.push({ name: 'upload-detail', params: { id: created.id } })
  } catch (err) {
    const data = (err as { response?: { data?: Record<string, string[]> } })?.response?.data
    error.value = data ? Object.values(data).flat().join(' ') : 'Dosya yüklenemedi.'
  } finally {
    uploading.value = false
    if (fileInput.value) fileInput.value.value = '' // allow choosing the same file again
  }
}

async function remove(upload: Upload) {
  if (!window.confirm(`"${upload.title}" silinsin mi? Belge ve ondan çıkarılan metin kalıcı olarak silinir.`)) return
  await practiceApi.deleteUpload(upload.id)
  uploads.value = uploads.value.filter((u) => u.id !== upload.id)
}

function size(bytes: number) {
  return bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`
}

onMounted(load)
</script>

<template>
  <div class="mx-auto max-w-3xl px-4 py-8 sm:px-6">
    <h1 class="mb-1 text-2xl font-semibold">Belgelerim</h1>
    <p class="mb-6 text-sm" style="color: var(--color-text-muted)">
      Kendi belgenizi yükleyin: özetini ve olay sırasını çıkarın, hakkında soru sorun, ilgili emsal kararları
      bulun. Belgeleriniz yalnızca size aittir.
    </p>

    <div class="mb-6 rounded-xl border p-4" style="border-color: var(--color-border); background: var(--color-surface)">
      <label for="upload-file" class="mb-1 block text-sm font-medium">Belge yükle</label>
      <input
        id="upload-file"
        ref="fileInput"
        type="file"
        accept=".pdf,.docx,.udf,.txt"
        class="block w-full text-sm"
        :disabled="uploading"
        @change="onFile"
      />
      <p class="mt-1 text-xs" style="color: var(--color-text-muted)">
        PDF, Word (.docx), UDF veya düz metin; en fazla 15 MB. Taranmış (resim) PDF'lerin metni okunamaz.
      </p>
      <p v-if="uploading" class="mt-2 text-sm" role="status">Yükleniyor ve metin çıkarılıyor…</p>
      <p v-if="error" class="mt-2 text-sm" style="color: var(--color-danger)" role="alert">{{ error }}</p>
    </div>

    <div v-if="loading" class="py-16 text-center" style="color: var(--color-text-muted)">Yükleniyor…</div>
    <p v-else-if="uploads.length === 0" class="py-10 text-center" style="color: var(--color-text-muted)">
      Henüz belge yüklemediniz.
    </p>
    <ul v-else class="space-y-2">
      <li
        v-for="u in uploads"
        :key="u.id"
        class="flex items-center justify-between gap-3 rounded-xl border p-3 text-sm"
        style="border-color: var(--color-border); background: var(--color-surface)"
      >
        <div class="min-w-0">
          <router-link :to="{ name: 'upload-detail', params: { id: u.id } }" class="font-medium hover:underline">
            {{ u.title }}
          </router-link>
          <p class="text-xs" style="color: var(--color-text-muted)">
            {{ u.original_name }} · {{ size(u.size) }} · {{ new Date(u.created_at).toLocaleDateString('tr-TR') }}
            <span v-if="STATUS_NOTE[u.text_status]" style="color: var(--color-danger)"> · {{ STATUS_NOTE[u.text_status] }}</span>
          </p>
        </div>
        <button class="shrink-0 text-xs" style="color: var(--color-danger)" @click="remove(u)">Sil</button>
      </li>
    </ul>
  </div>
</template>
