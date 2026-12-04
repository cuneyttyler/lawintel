<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

import * as adminCrawler from '@/api/adminCrawler'
import type { Coverage, CrawlJob, CrawlMode, CrawlStatus, MissedSearch, NormTypeChoice, SourceCoverage } from '@/api/adminCrawler'

const coverage = ref<Coverage | null>(null)
const jobs = ref<CrawlJob[]>([])
const defaultKeywordsHint = ref('')
const missedSearches = ref<MissedSearch[]>([])

const sourceId = ref<number | null>(null)
const mode = ref<CrawlMode>('date_range')
const seedKeywords = ref('')
const maxPages = ref(5)
const pageSize = ref(100)
const dateFrom = ref('')
const dateTo = ref(new Date().toISOString().slice(0, 10))
const refreshExisting = ref(false)
// Full list only, optional: decisions dated before it are not fetched.
const oldestDate = ref('')
// Mevzuat full crawl: which norm types to walk. Empty array = all.
const normTypeCodes = ref<string[]>([])

const starting = ref(false)
const startError = ref('')
const busyJob = ref<string | null>(null)

const MODE_LABELS: Record<CrawlMode, string> = {
  date_range: 'Tarih aralığı (o tarihlerdeki tüm kararlar)',
  full: 'Tam liste',
  seed_keywords: 'Anahtar kelime taraması',
}

// --- daily update -------------------------------------------------------------
const runningDaily = ref<number | null>(null)
const dailyError = ref('')

function dailyReads(s: SourceCoverage) {
  const plan = coverage.value?.daily
  if (!plan) return ''
  return s.daily_by_date
    ? `Son ${plan.lookback_days} günün kararları, gün gün`
    : `Listenin başından, art arda ${plan.known_pages} sayfada yeni belge çıkmayana kadar; ${plan.thorough_day} gecesi listenin tamamı`
}

function dailyOutcome(s: SourceCoverage) {
  const last = s.latest_daily
  if (!last) return 'Henüz çalışmadı'
  if (last.status === 'done') return `${number(last.documents_created)} yeni belge`
  return STATUS_LABELS[last.status]
}

async function runDaily(s: SourceCoverage) {
  runningDaily.value = s.id
  dailyError.value = ''
  try {
    await adminCrawler.runDailyNow(s.id)
    await Promise.all([loadJobs(), loadCoverage()])
  } catch (err) {
    dailyError.value = errorText(err, 'Günlük güncelleme başlatılamadı.')
  } finally {
    runningDaily.value = null
  }
}

// --- archive crawl (backfill) ---------------------------------------------------
const today = new Date().toISOString().slice(0, 10)

/** How many days a date-range crawl will walk through, when both dates are set. */
const dayCount = computed(() => {
  if (!dateFrom.value || !dateTo.value) return 0
  const days = (Date.parse(dateTo.value) - Date.parse(dateFrom.value)) / 86400000 + 1
  return days > 0 ? Math.round(days) : 0
})

const MODE_EXPLANATIONS: Record<CrawlMode, string> = {
  date_range: 'Seçilen aralıktaki her gün ayrı ayrı okunur, en yeni günden en eskiye; her günün bütün sayfaları alınır. Aralığın sonuna gelince tarama biter.',
  full: 'Kaynağın bütün listesi baştan sona okunur; mevzuatta her mevzuat türü ayrı ayrı. Listenin sonuna gelince tarama biter.',
  seed_keywords: 'Her anahtar kelime sitenin kendi aramasında aranır ve sonuçlarının ilk sayfaları alınır. Kapsamlı değildir; tarih aralığıyla taranamayan bir konuyu tamamlamak içindir.',
}

// Only sources the backend has a crawler for.
const crawlable = computed(() => (coverage.value?.sources ?? []).filter((s) => s.crawl_modes.length > 0))
const selected = computed<SourceCoverage | undefined>(() => crawlable.value.find((s) => s.id === sourceId.value))

// Mevzuat norm types selectable for the current source; empty for others.
const normTypeChoices = computed<NormTypeChoice[]>(() => selected.value?.norm_type_choices ?? [])
const showNormTypeSelect = computed(() => mode.value === 'full' && normTypeChoices.value.length > 0)

// Keep the chosen mode valid for the chosen source.
watch(selected, (source) => {
  if (source && !source.crawl_modes.includes(mode.value)) mode.value = source.crawl_modes[0]
  normTypeCodes.value = []   // a new source starts with all norm types
})

async function loadCoverage() {
  coverage.value = await adminCrawler.getCoverage()
  if (sourceId.value === null && crawlable.value.length) {
    // Start on a court that can be read by date: the usual archive crawl.
    sourceId.value = (crawlable.value.find((s) => s.crawl_modes.includes('date_range')) ?? crawlable.value[0]).id
  }
}

async function loadJobs() {
  jobs.value = await adminCrawler.listCrawlJobs()
}

async function loadDefaultKeywords() {
  defaultKeywordsHint.value = (await adminCrawler.getDefaultKeywords()).join(', ')
}

async function loadMissedSearches() {
  missedSearches.value = await adminCrawler.getMissedSearches()
}

// Adds what users searched for and did not find to the keyword box.
function useMissedSearches() {
  const current = seedKeywords.value.split(',').map((k) => k.trim()).filter(Boolean)
  const merged = [...new Set([...current, ...missedSearches.value.map((m) => m.query)])]
  seedKeywords.value = merged.join(', ')
}

// Mevzuat norm type multi-select helpers.
function selectAllNorms() {
  normTypeCodes.value = normTypeChoices.value.map((c) => c.code)
}
function selectNoneNorms() {
  normTypeCodes.value = []
}

function errorText(err: unknown, fallback: string) {
  const data = (err as { response?: { data?: unknown } })?.response?.data
  if (!data) return fallback
  if (typeof data === 'string') return data
  return Object.values(data as Record<string, unknown>).flat().join(' ') || fallback
}

async function startCrawl() {
  if (sourceId.value === null) return
  starting.value = true
  startError.value = ''
  try {
    await adminCrawler.startCrawlJob({
      source: sourceId.value,
      mode: mode.value,
      page_size: pageSize.value,
      refresh_existing: refreshExisting.value,
      ...(mode.value === 'seed_keywords'
        ? {
            seed_keywords: seedKeywords.value.split(',').map((k) => k.trim()).filter(Boolean),
            max_pages: maxPages.value,
          }
        : {}),
      ...(mode.value === 'date_range' ? { date_from: dateFrom.value, date_to: dateTo.value } : {}),
      ...(mode.value === 'full' && oldestDate.value ? { date_from: oldestDate.value } : {}),
      // Mevzuat full crawl: only send codes when some (but not all) are picked.
      ...(mode.value === 'full' && showNormTypeSelect.value && normTypeCodes.value.length && normTypeCodes.value.length < normTypeChoices.value.length
        ? { norm_type_codes: normTypeCodes.value }
        : {}),
    })
    seedKeywords.value = ''
    await Promise.all([loadJobs(), loadCoverage(), loadMissedSearches()])
  } catch (err) {
    startError.value = errorText(err, 'Tarama başlatılamadı.')
  } finally {
    starting.value = false
  }
}

async function control(job: CrawlJob, action: 'pause' | 'resume' | 'cancel') {
  if (action === 'cancel' && !window.confirm('Bu tarama iptal edilsin mi? İptal edilen tarama sürdürülemez.')) return
  busyJob.value = job.id
  try {
    const updated = await adminCrawler.controlCrawlJob(job.id, action)
    const idx = jobs.value.findIndex((j) => j.id === job.id)
    if (idx !== -1) jobs.value[idx] = updated
  } catch {
    await loadJobs() // its state changed under us; show what it is now
  } finally {
    busyJob.value = null
  }
}

const STATUS_LABELS: Record<CrawlStatus, string> = {
  pending: 'Bekliyor', running: 'Çalışıyor', paused: 'Duraklatıldı',
  done: 'Tamamlandı', cancelled: 'İptal edildi', error: 'Hata',
}

function statusColor(status: CrawlStatus) {
  if (status === 'done') return '#0d7a5f'
  if (status === 'error') return '#b3261e'
  if (status === 'paused') return '#a15c00'
  if (status === 'running') return 'var(--color-primary)'
  return 'var(--color-text-muted)'
}

// Labels for mevzuat norm type codes, independent of the selected source
// (job history may show mevzuat jobs while another source is selected).
const NORM_TYPE_LABELS: Record<string, string> = {
  '1': 'Kanunlar', '2': 'Tüzükler', '3': 'Yönetmelik', '4': 'KHK', '5': 'Mülga Kanun',
  '7': 'Kurum ve Kuruluş Yönetmelikleri', '8': 'Üniversite Yönetmelikleri', '9': 'Tebliğler',
  '10': 'Yönetmelik', '19': 'Cumhurbaşkanı Kararnameleri', '20': 'Cumhurbaşkanı Kararları',
  '21': 'Cumhurbaşkanlığı Yönetmelikleri', '22': 'Genelgeler',
}

function modeSummary(job: CrawlJob) {
  if (job.mode === 'date_range') return `${job.date_from} – ${job.date_to}`
  if (job.mode === 'full') {
    if (job.source_key.startsWith('tr-mevzuat')) {
      return job.norm_type_codes?.length
        ? `tam liste (${job.norm_type_codes.map((c) => NORM_TYPE_LABELS[c] ?? `tür ${c}`).join(', ')})`
        : 'tam liste (tüm mevzuat türleri)'
    }
    return 'tam liste'
  }
  return 'anahtar kelime'
}

function isActive(job: CrawlJob) {
  return job.status === 'pending' || job.status === 'running' || job.status === 'paused'
}

function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleString('tr-TR') : '—'
}

const number = (n: number) => n.toLocaleString('tr-TR')

let pollTimer: ReturnType<typeof setInterval> | null = null

onMounted(async () => {
  await Promise.all([loadCoverage(), loadJobs(), loadDefaultKeywords(), loadMissedSearches()])
  // The crawl runs on a background worker; this re-reads its state while
  // anything is in flight, and the coverage numbers along with it.
  pollTimer = setInterval(() => {
    if (jobs.value.some((j) => j.status === 'running' || j.status === 'pending')) {
      loadJobs()
      loadCoverage()
    }
  }, 4000)
})

onUnmounted(() => {
  if (pollTimer) clearInterval(pollTimer)
})
</script>

<template>
  <div>
    <h2 class="mb-1 text-lg font-semibold">Kapsam</h2>
    <p class="mb-3 text-sm" style="color: var(--color-text-muted)">
      Dizinde ne kadar belge olduğu, hangi tarihleri kapsadığı ve en son ne zaman güncellendiği.
      <template v-if="coverage">
        Toplam <strong>{{ number(coverage.total_documents) }}</strong> belge;
        {{ number(coverage.total_without_embedding) }} tanesi anlamsal arama için sırada.
      </template>
    </p>
    <div class="mb-8 overflow-x-auto rounded-lg border" style="border-color: var(--color-border)">
      <table class="w-full text-sm">
        <thead>
          <tr class="text-left text-xs" style="color: var(--color-text-muted)">
            <th class="px-3 py-2">Kaynak</th>
            <th class="px-3 py-2 text-right">Belge</th>
            <th class="px-3 py-2">Karar tarihleri</th>
            <th class="px-3 py-2 text-right">Daire</th>
            <th class="px-3 py-2 text-right" title="Kaynağın listesindeki künyesi metninkiyle uyuşmayan belge / tarihi bulunamayan karar">Künye sorunu</th>
            <th class="px-3 py-2">Son günlük güncelleme</th>
            <th class="px-3 py-2">Son arşiv taraması</th>
            <th class="px-3 py-2 text-right">Hatalı</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in coverage?.sources ?? []" :key="s.key" class="border-t" style="border-color: var(--color-border)">
            <td class="px-3 py-2">
              {{ s.name }}
              <span v-if="s.active_job" class="ml-1 text-xs" style="color: var(--color-primary)">● arşiv taranıyor</span>
              <span v-if="s.daily_job" class="ml-1 text-xs" style="color: var(--color-accent)">● güncelleniyor</span>
            </td>
            <td class="px-3 py-2 text-right tabular-nums">{{ number(s.documents) }}</td>
            <td class="px-3 py-2">
              <template v-if="s.earliest_decision">{{ s.earliest_decision }} – {{ s.latest_decision }}</template>
              <template v-else>—</template>
            </td>
            <td class="px-3 py-2 text-right tabular-nums">{{ s.chambers || '—' }}</td>
            <td class="px-3 py-2 text-right tabular-nums" :title="`${s.listing_mismatches} künye uyuşmazlığı, ${s.without_date} tarihsiz karar`">
              {{ s.listing_mismatches + s.without_date || '—' }}
            </td>
            <td class="px-3 py-2">{{ formatDate(s.last_daily_run) }}</td>
            <td class="px-3 py-2">{{ formatDate(s.last_completed_crawl) }}</td>
            <td class="px-3 py-2 text-right tabular-nums">{{ s.failed_jobs || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <h2 class="mb-1 text-lg font-semibold">Günlük güncelleme <span class="text-sm font-normal" style="color: var(--color-text-muted)">— otomatik</span></h2>
    <p class="mb-3 text-sm" style="color: var(--color-text-muted)">
      Her kaynak her gün {{ coverage?.daily.times.join(' ve ') }}'te yeni yayımlananlar için kendiliğinden taranır. Bunu
      başlatmanız gerekmez ve bir arşiv taraması sürerken de çalışır. Dizinde olan belgeler yeniden indirilmez.
    </p>
    <div class="mb-2 overflow-x-auto rounded-lg border" style="border-color: var(--color-border)" data-testid="daily-table">
      <table class="w-full text-sm">
        <thead>
          <tr class="text-left text-xs" style="color: var(--color-text-muted)">
            <th class="px-3 py-2">Kaynak</th>
            <th class="px-3 py-2">Ne okur</th>
            <th class="px-3 py-2">Son çalışma</th>
            <th class="px-3 py-2"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in crawlable" :key="s.key" class="border-t" style="border-color: var(--color-border)">
            <td class="px-3 py-2">{{ s.name }}</td>
            <td class="px-3 py-2 text-xs" style="color: var(--color-text-muted)">{{ dailyReads(s) }}</td>
            <td class="px-3 py-2 text-xs">
              <template v-if="s.latest_daily">{{ formatDate(s.latest_daily.created_at) }} · </template>{{ dailyOutcome(s) }}
            </td>
            <td class="px-3 py-2 text-right">
              <span v-if="s.daily_job" class="text-xs" style="color: var(--color-accent)">● çalışıyor</span>
              <button
                v-else type="button"
                class="whitespace-nowrap rounded-md border px-2 py-1 text-xs disabled:opacity-50" style="border-color: var(--color-border)"
                :disabled="runningDaily === s.id" :aria-label="`${s.name} için şimdi güncelle`"
                @click="runDaily(s)"
              >
                Şimdi güncelle
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="dailyError" class="mb-2 text-xs" style="color: #b3261e" role="alert">{{ dailyError }}</p>
    <p class="mb-8 text-xs" style="color: var(--color-text-muted)">
      Tarih aralığıyla okunabilen kaynaklarda son {{ coverage?.daily.lookback_days }} gün her seferinde yeniden okunur,
      çünkü mahkemeler kararları gecikmeli yayımlar. Bir kaynak 36 saat güncellenmezse günlük operasyon e-postası uyarır.
    </p>

    <h2 class="mb-1 text-lg font-semibold">Arşiv taraması <span class="text-sm font-normal" style="color: var(--color-text-muted)">— elle başlatılır, bitince durur</span></h2>
    <p class="mb-4 text-sm" style="color: var(--color-text-muted)">
      Bir kaynağın geçmişini dizine almak için. Her kaynak için aynı anda tek arşiv taraması çalışır; günlük güncellemeyle
      birlikte çalışırken ikisi aynı siteye birlikte yüklenmez, istekleri sırayla gider (her siteye en çok saniyede bir istek).
      Dizinde zaten olan belgeler atlanır.
    </p>

    <form class="mb-8 space-y-3 rounded-lg border p-4" style="border-color: var(--color-border)" @submit.prevent="startCrawl">
      <div class="flex flex-wrap gap-3">
        <div class="min-w-0 flex-1" style="min-width: 220px">
          <label for="crawl-source" class="mb-1 block text-sm font-medium">Kaynak</label>
          <select
            id="crawl-source"
            v-model="sourceId"
            class="w-full rounded-lg border px-3 py-2"
            style="border-color: var(--color-border); background: var(--color-surface)"
          >
            <option v-for="s in crawlable" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select>
        </div>
        <div class="min-w-0 flex-1" style="min-width: 220px">
          <label for="crawl-mode" class="mb-1 block text-sm font-medium">Tarama türü</label>
          <select
            id="crawl-mode"
            v-model="mode"
            class="w-full rounded-lg border px-3 py-2"
            style="border-color: var(--color-border); background: var(--color-surface)"
          >
            <option v-for="m in selected?.crawl_modes ?? []" :key="m" :value="m">{{ MODE_LABELS[m] }}</option>
          </select>
        </div>
      </div>

      <p class="rounded-lg px-3 py-2 text-xs" style="background: var(--color-bg)" data-testid="mode-explanation">
        {{ MODE_EXPLANATIONS[mode] }}
      </p>

      <div v-if="showNormTypeSelect" class="rounded-lg border p-3" style="border-color: var(--color-border)">
        <div class="mb-2 flex flex-wrap items-center gap-2">
          <span class="text-sm font-medium">Mevzuat türü</span>
          <button
            type="button"
            class="rounded-md border px-2 py-0.5 text-xs"
            style="border-color: var(--color-border)"
            @click="selectAllNorms"
          >
            Tümünü seç
          </button>
          <button
            type="button"
            class="rounded-md border px-2 py-0.5 text-xs"
            style="border-color: var(--color-border)"
            @click="selectNoneNorms"
          >
            Hiçbiri
          </button>
          <span v-if="!normTypeCodes.length" class="text-xs" style="color: var(--color-text-muted)">
            (hiçbiri seçilmedi — tüm türler taranır)
          </span>
        </div>
        <div class="grid grid-cols-2 gap-1 sm:grid-cols-3" data-testid="norm-type-select">
          <label
            v-for="choice in normTypeChoices"
            :key="choice.code"
            class="flex items-center gap-2 rounded-md border px-2 py-1.5 text-sm"
            style="border-color: var(--color-border); background: var(--color-surface)"
          >
            <input
              v-model="normTypeCodes"
              type="checkbox"
              :value="choice.code"
            />
            {{ choice.label }}
          </label>
        </div>
      </div>

      <div v-if="mode === 'date_range'" class="flex flex-wrap items-center gap-4">
        <label class="text-sm">
          Başlangıç
          <input
            v-model="dateFrom" type="date" required
            class="ml-2 rounded-lg border px-2 py-1"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
        </label>
        <label class="text-sm">
          Bitiş
          <input
            v-model="dateTo" type="date" required :max="today"
            class="ml-2 rounded-lg border px-2 py-1"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
        </label>
        <span v-if="dayCount" class="text-xs" style="color: var(--color-text-muted)">
          {{ number(dayCount) }} gün taranacak
        </span>
      </div>

      <div v-if="mode === 'full'" class="flex flex-wrap items-center gap-3">
        <label class="text-sm">
          En eski karar tarihi
          <input
            v-model="oldestDate" type="date" :max="today"
            class="ml-2 rounded-lg border px-2 py-1"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
        </label>
        <span class="text-xs" style="color: var(--color-text-muted)">
          İsteğe bağlı. Liste yine sonuna kadar okunur, bu tarihten eski kararlar indirilmez. Mevzuatta boş bırakın.
        </span>
      </div>

      <div v-if="mode === 'seed_keywords'">
        <label for="crawl-keywords" class="mb-1 block text-sm font-medium">
          Anahtar kelimeler (virgülle ayrılmış; boş bırakılırsa varsayılan liste)
        </label>
        <textarea
          id="crawl-keywords"
          v-model="seedKeywords"
          rows="3"
          :placeholder="defaultKeywordsHint"
          class="w-full rounded-lg border px-3 py-2 text-sm"
          style="border-color: var(--color-border); background: var(--color-surface)"
        />
        <button
          v-if="missedSearches.length"
          type="button"
          class="mt-1 text-xs underline"
          style="color: var(--color-primary)"
          :title="missedSearches.slice(0, 15).map((m) => `${m.query} (${m.count})`).join(', ')"
          @click="useMissedSearches"
        >
          Kullanıcıların arayıp bulamadığı {{ missedSearches.length }} sorguyu ekle
        </button>
      </div>

      <div class="flex flex-wrap items-center gap-4">
        <label v-if="mode === 'seed_keywords'" class="text-sm">
          Anahtar kelime başına en çok sayfa
          <input
            v-model.number="maxPages" type="number" min="1" max="300"
            class="ml-2 w-20 rounded-lg border px-2 py-1"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
        </label>
        <label class="text-sm">
          Sayfa boyutu
          <input
            v-model.number="pageSize" type="number" min="1" max="100"
            class="ml-2 w-20 rounded-lg border px-2 py-1"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
        </label>
        <label class="flex items-center gap-2 text-sm">
          <input v-model="refreshExisting" type="checkbox" />
          Dizindeki belgeleri de yeniden indir
        </label>
      </div>

      <button
        type="submit"
        class="rounded-lg px-5 py-2.5 text-sm font-medium disabled:opacity-50"
        style="background: var(--color-primary); color: var(--color-primary-contrast)"
        :disabled="starting || sourceId === null || !!selected?.active_job"
      >
        {{ starting ? 'Başlatılıyor…' : 'Arşiv taramasını başlat' }}
      </button>
      <p v-if="selected?.active_job" class="text-xs" style="color: var(--color-text-muted)">
        Bu kaynak için bitmemiş bir arşiv taraması var; yenisini başlatmadan önce onu bitirin veya iptal edin.
      </p>
      <p v-if="startError" class="text-xs" style="color: #b3261e">{{ startError }}</p>
    </form>

    <h2 class="mb-3 text-lg font-semibold">Tarama Geçmişi</h2>
    <div class="space-y-2">
      <div
        v-for="job in jobs"
        :key="job.id"
        class="rounded-lg border px-4 py-3 text-sm"
        style="border-color: var(--color-border); background: var(--color-surface)"
      >
        <div class="flex flex-wrap items-center gap-2">
          <span class="font-medium">{{ job.source_name }}</span>
          <span
            class="rounded-full border px-2 py-0.5 text-xs"
            :style="`border-color: var(--color-border); color: ${job.kind === 'daily' ? 'var(--color-accent)' : 'var(--color-text-muted)'}`"
          >
            {{ job.kind === 'daily' ? 'Günlük güncelleme' : 'Arşiv taraması' }}
          </span>
          <span style="color: var(--color-text-muted)">({{ modeSummary(job) }})</span>
          <span class="rounded-full px-2 py-0.5 text-xs font-medium" :style="`color: ${statusColor(job.status)}`">
            {{ STATUS_LABELS[job.status] }}
          </span>
          <span v-if="job.progress && job.progress.units_total > 1" class="text-xs" style="color: var(--color-text-muted)">
            {{ job.progress.units_done }}/{{ job.progress.units_total }}
          </span>
          <span v-if="job.current_status_note" class="min-w-0 truncate" style="color: var(--color-text-muted)">
            — {{ job.current_status_note }}
          </span>
          <span v-if="isActive(job)" class="ml-auto flex shrink-0 gap-1">
            <button
              v-if="job.status !== 'paused'"
              class="rounded-md border px-2 py-1 text-xs disabled:opacity-50"
              style="border-color: var(--color-border)"
              :disabled="busyJob === job.id"
              @click="control(job, 'pause')"
            >
              Duraklat
            </button>
            <button
              v-else
              class="rounded-md border px-2 py-1 text-xs disabled:opacity-50"
              style="border-color: var(--color-border)"
              :disabled="busyJob === job.id"
              @click="control(job, 'resume')"
            >
              Sürdür
            </button>
            <button
              class="rounded-md border px-2 py-1 text-xs disabled:opacity-50"
              style="border-color: var(--color-border); color: #b3261e"
              :disabled="busyJob === job.id"
              @click="control(job, 'cancel')"
            >
              İptal
            </button>
          </span>
        </div>
        <p class="mt-1 text-xs" style="color: var(--color-text-muted)">
          {{ number(job.documents_created) }} yeni · {{ number(job.documents_skipped) }} zaten vardı ·
          {{ number(job.documents_updated) }} güncellendi
          <span v-if="job.documents_failed"> · {{ number(job.documents_failed) }} alınamadı</span>
          <span v-if="job.requested_by_email"> · {{ job.requested_by_email }}</span>
          <span v-else> · otomatik</span>
          · {{ formatDate(job.created_at) }}
        </p>
        <p v-if="job.error_log" class="mt-1 whitespace-pre-line text-xs" style="color: #b3261e">
          {{ job.error_log.slice(0, 300) }}
        </p>
      </div>
      <p v-if="!jobs.length" class="text-sm" style="color: var(--color-text-muted)">Henüz tarama çalıştırılmadı.</p>
    </div>
  </div>
</template>
