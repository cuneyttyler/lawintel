<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { createSession } from '@/api/chat'
import * as practiceApi from '@/api/practice'
import type { DocumentListItem, UploadDetail } from '@/api/types'
import DocumentCard from '@/components/DocumentCard.vue'

const props = defineProps<{ id: string }>()
const router = useRouter()

const upload = ref<UploadDetail | null>(null)
const loading = ref(true)
const analyzing = ref(false)
const analysisError = ref('')
const startingChat = ref(false)

const precedents = ref<DocumentListItem[] | null>(null)
const precedentQuery = ref('')
const findingPrecedents = ref(false)

function apiMessage(err: unknown, fallback: string) {
  return (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? fallback
}

async function load() {
  loading.value = true
  upload.value = null
  precedents.value = null
  try {
    upload.value = await practiceApi.getUpload(props.id)
  } catch {
    router.replace({ name: 'uploads' })
  } finally {
    loading.value = false
  }
}

async function analyze() {
  analyzing.value = true
  analysisError.value = ''
  try {
    upload.value = await practiceApi.analyzeUpload(props.id)
  } catch (err) {
    analysisError.value = apiMessage(err, 'Belge incelenemedi.')
  } finally {
    analyzing.value = false
  }
}

async function findPrecedents() {
  findingPrecedents.value = true
  try {
    const found = await practiceApi.uploadPrecedents(props.id)
    precedents.value = found.results
    precedentQuery.value = found.query
  } finally {
    findingPrecedents.value = false
  }
}

async function ask() {
  startingChat.value = true
  try {
    const session = await createSession(undefined, undefined, props.id)
    router.push({ name: 'chat', params: { id: session.id } })
  } finally {
    startingChat.value = false
  }
}

onMounted(load)
watch(() => props.id, load)
</script>

<template>
  <div class="mx-auto max-w-3xl px-4 py-8 sm:px-6">
    <router-link to="/belgelerim" class="mb-4 inline-block text-sm" style="color: var(--color-primary)">
      ← Belgelerime dön
    </router-link>

    <div v-if="loading" class="py-10 text-center" style="color: var(--color-text-muted)">Yükleniyor…</div>

    <template v-else-if="upload">
      <h1 class="text-xl font-semibold">{{ upload.title }}</h1>
      <p class="mb-4 text-xs" style="color: var(--color-text-muted)">
        {{ upload.original_name }} · {{ new Date(upload.created_at).toLocaleString('tr-TR') }}
      </p>

      <div
        v-if="upload.text_status !== 'ok'"
        class="mb-4 rounded-lg border px-3 py-2 text-sm"
        style="border-color: var(--color-danger); color: var(--color-danger)"
        role="alert"
      >
        <template v-if="upload.text_status === 'empty'">
          Bu belgede okunabilir metin bulunamadı. Taranmış (resim) bir PDF olabilir; bu tür belgeler özetlenemez ve
          hakkında soru sorulamaz.
        </template>
        <template v-else>Bu dosya okunamadı. Bozuk ya da parola korumalı olabilir.</template>
      </div>

      <div v-else class="mb-6 flex flex-wrap gap-2">
        <button
          class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
          :disabled="startingChat"
          @click="ask"
        >
          💬 Bu belge hakkında soru sor
        </button>
        <button
          v-if="!upload.analyzed_at"
          class="rounded-lg border px-4 py-2 text-sm font-medium disabled:opacity-60"
          style="border-color: var(--color-border)"
          :disabled="analyzing"
          @click="analyze"
        >
          {{ analyzing ? 'İnceleniyor…' : '✨ Özet ve kronoloji çıkar' }}
        </button>
        <button
          class="rounded-lg border px-4 py-2 text-sm font-medium disabled:opacity-60"
          style="border-color: var(--color-border)"
          :disabled="findingPrecedents"
          @click="findPrecedents"
        >
          {{ findingPrecedents ? 'Aranıyor…' : '🔍 İlgili emsalleri bul' }}
        </button>
      </div>
      <p v-if="analysisError" class="mb-4 text-sm" style="color: var(--color-danger)" role="alert">{{ analysisError }}</p>

      <section
        v-if="upload.analyzed_at"
        class="mb-6 rounded-xl border p-4"
        style="border-color: var(--color-border); background: var(--color-surface)"
        data-testid="upload-analysis"
      >
        <h2 class="mb-1 text-sm font-semibold">
          Özet <span class="ml-1 text-xs font-normal" style="color: var(--color-text-muted)">yapay zekâ tarafından yazıldı — belgeyle karşılaştırın</span>
        </h2>
        <p class="whitespace-pre-line text-sm">{{ upload.summary }}</p>
        <template v-if="upload.chronology.length">
          <h3 class="mb-1 mt-3 text-sm font-semibold">Kronoloji</h3>
          <ul class="space-y-1 text-sm">
            <li v-for="(entry, i) in upload.chronology" :key="i">
              <span class="font-medium">{{ entry.date }}</span> — {{ entry.event }}
            </li>
          </ul>
        </template>
      </section>

      <section v-if="precedents" class="mb-6" data-testid="upload-precedents">
        <h2 class="mb-1 text-sm font-semibold">İlgili emsaller</h2>
        <p class="mb-2 text-xs" style="color: var(--color-text-muted)">
          Belgede en sık geçen terimlerle arandı: {{ precedentQuery || '—' }}
        </p>
        <p v-if="precedents.length === 0" class="text-sm" style="color: var(--color-text-muted)">
          Dizinde bu belgeyle ilgili bir karar veya mevzuat bulunamadı.
        </p>
        <div v-else class="space-y-3">
          <DocumentCard v-for="doc in precedents" :key="doc.id" :doc="doc" />
        </div>
      </section>

      <section v-if="upload.full_text">
        <h2 class="mb-2 text-sm font-semibold">Belge metni</h2>
        <div
          class="whitespace-pre-line rounded-xl border p-5 text-sm leading-relaxed"
          style="border-color: var(--color-border); background: var(--color-surface)"
        >
          {{ upload.full_text }}
        </div>
      </section>
    </template>
  </div>
</template>
