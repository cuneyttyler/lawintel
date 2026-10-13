<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

import * as adminCrawler from '@/api/adminCrawler'
import type { CrawlJob } from '@/api/adminCrawler'
import { listSources } from '@/api/jurisdictions'
import type { Source } from '@/api/types'

const sources = ref<Source[]>([])
const jobs = ref<CrawlJob[]>([])
const defaultKeywordsHint = ref('')

const sourceId = ref<number | null>(null)
const seedKeywords = ref('')
const maxPages = ref(5)
const pageSize = ref(20)

const starting = ref(false)
const startError = ref('')

const AYM_KEY = 'tr-aym'
function isAym() {
  return sources.value.find((s) => s.id === sourceId.value)?.key === AYM_KEY
}

async function loadSources() {
  sources.value = await listSources()
  if (sources.value.length && sourceId.value === null) sourceId.value = sources.value[0].id
}

async function loadJobs() {
  jobs.value = await adminCrawler.listCrawlJobs()
}

async function loadDefaultKeywords() {
  const kws = await adminCrawler.getDefaultKeywords()
  defaultKeywordsHint.value = kws.join(', ')
}

async function startCrawl() {
  if (sourceId.value === null) return
  starting.value = true
  startError.value = ''
  try {
    const keywords = isAym()
      ? undefined
      : seedKeywords.value.split(',').map((k) => k.trim()).filter(Boolean)
    await adminCrawler.startCrawlJob({
      source: sourceId.value,
      seed_keywords: keywords,
      max_pages: maxPages.value,
      page_size: pageSize.value,
    })
    seedKeywords.value = ''
    await loadJobs()
  } catch (err) {
    const detail = (err as { response?: { data?: unknown } })?.response?.data
    startError.value = typeof detail === 'string' ? detail : JSON.stringify(detail) || 'Crawl başlatılamadı.'
  } finally {
    starting.value = false
  }
}

function statusLabel(status: CrawlJob['status']) {
  return { pending: 'Bekliyor', running: 'Çalışıyor', done: 'Tamamlandı', error: 'Hata' }[status]
}

function statusColor(status: CrawlJob['status']) {
  if (status === 'done') return '#0d7a5f'
  if (status === 'error') return '#b3261e'
  if (status === 'running') return 'var(--color-primary)'
  return 'var(--color-text-muted)'
}

let pollTimer: ReturnType<typeof setInterval> | null = null

onMounted(async () => {
  await Promise.all([loadSources(), loadJobs(), loadDefaultKeywords()])
  // Simple polling refresh while any job is running/pending — the crawler
  // itself runs in a background thread server-side (apps.ingestion.crawler),
  // this just re-fetches status rather than streaming it.
  pollTimer = setInterval(() => {
    if (jobs.value.some((j) => j.status === 'running' || j.status === 'pending')) loadJobs()
  }, 4000)
})

onUnmounted(() => {
  if (pollTimer) clearInterval(pollTimer)
})
</script>

<template>
  <div>
    <h2 class="mb-1 text-lg font-semibold">Yeni Crawl Başlat</h2>
    <p class="mb-4 text-sm" style="color: var(--color-text-muted)">
      AYM boş sorguyla tam arşivi tarayabilir (anahtar kelime gerekmez). Yargıtay, Danıştay ve
      mevzuat.gov.tr boş sorguyu reddediyor — bu kaynaklar için anahtar kelime taraması yapılır; boş
      bırakılırsa varsayılan liste kullanılır.
    </p>

    <form class="mb-8 space-y-3 rounded-lg border p-4" style="border-color: var(--color-border)" @submit.prevent="startCrawl">
      <div>
        <label class="mb-1 block text-sm font-medium">Kaynak</label>
        <select
          v-model="sourceId"
          class="w-full rounded-lg border px-3 py-2"
          style="border-color: var(--color-border); background: var(--color-surface)"
        >
          <option v-for="s in sources" :key="s.id" :value="s.id">{{ s.name }} ({{ s.key }})</option>
        </select>
      </div>

      <div v-if="!isAym()">
        <label class="mb-1 block text-sm font-medium">Anahtar kelimeler (virgülle ayrılmış)</label>
        <textarea
          v-model="seedKeywords"
          rows="3"
          :placeholder="defaultKeywordsHint"
          class="w-full rounded-lg border px-3 py-2 text-sm"
          style="border-color: var(--color-border); background: var(--color-surface)"
        />
      </div>

      <div class="flex gap-4">
        <label class="text-sm">
          Anahtar kelime başına maks. sayfa
          <input
            v-model.number="maxPages"
            type="number" min="1" max="300"
            class="ml-2 w-20 rounded-lg border px-2 py-1"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
        </label>
        <label class="text-sm">
          Sayfa boyutu
          <input
            v-model.number="pageSize"
            type="number" min="1" max="100"
            class="ml-2 w-20 rounded-lg border px-2 py-1"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
        </label>
      </div>

      <button
        type="submit"
        class="rounded-lg px-5 py-2.5 text-sm font-medium disabled:opacity-50"
        style="background: var(--color-primary); color: var(--color-primary-contrast)"
        :disabled="starting || sourceId === null"
      >
        {{ starting ? 'Başlatılıyor…' : 'Crawl Başlat' }}
      </button>
      <p v-if="startError" class="text-xs" style="color: #b3261e">{{ startError }}</p>
    </form>

    <h2 class="mb-3 text-lg font-semibold">Crawl Geçmişi</h2>
    <div class="space-y-2">
      <div
        v-for="job in jobs"
        :key="job.id"
        class="rounded-lg border px-4 py-3 text-sm"
        style="border-color: var(--color-border); background: var(--color-surface)"
      >
        <div class="flex flex-wrap items-center gap-2">
          <span class="font-medium">{{ job.source_name }}</span>
          <span style="color: var(--color-text-muted)">({{ job.mode === 'full' ? 'tam arşiv' : 'anahtar kelime' }})</span>
          <span class="rounded-full px-2 py-0.5 text-xs font-medium" :style="`color: ${statusColor(job.status)}`">
            {{ statusLabel(job.status) }}
          </span>
          <span v-if="job.current_status_note" style="color: var(--color-text-muted)">— {{ job.current_status_note }}</span>
        </div>
        <p class="mt-1 text-xs" style="color: var(--color-text-muted)">
          {{ job.queries_processed }} sorgu işlendi · {{ job.documents_created }} yeni · {{ job.documents_updated }} güncellendi
          <span v-if="job.requested_by_email"> · {{ job.requested_by_email }}</span>
        </p>
        <p v-if="job.error_log" class="mt-1 text-xs" style="color: #b3261e">{{ job.error_log.slice(0, 300) }}</p>
      </div>
      <p v-if="!jobs.length" class="text-sm" style="color: var(--color-text-muted)">Henüz crawl çalıştırılmadı.</p>
    </div>
  </div>
</template>
