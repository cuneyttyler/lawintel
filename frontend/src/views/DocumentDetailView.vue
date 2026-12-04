<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import SubscribeHint from '@/components/SubscribeHint.vue'

import { createSession } from '@/api/chat'
import {
  getDocument,
  getDocumentReferences,
  listSimilarDocuments,
  searchDocuments,
  summarizeDocument,
} from '@/api/documents'
import * as practiceApi from '@/api/practice'
import type { DocumentDetail, DocumentListItem, DocumentReference, Folder, Matter } from '@/api/types'
import DocumentCard from '@/components/DocumentCard.vue'
import DocumentFacts from '@/components/DocumentFacts.vue'

const props = defineProps<{ id: string }>()
const router = useRouter()
const route = useRoute()

const doc = ref<DocumentDetail | null>(null)
const loading = ref(true)
const startingChat = ref(false)

// AI summary (main doc).
const summarizing = ref(false)
const summaryError = ref('')
const auth = useAuthStore()

// Similar decisions.
const similar = ref<DocumentListItem[]>([])
const similarAvailable = ref(true)

// Saving to the library.
const folders = ref<Folder[]>([])
const showSave = ref(false)
const saveFolder = ref('')
const saveNote = ref('')
const saveTags = ref('')
const saving = ref(false)
const saved = ref(false)
const saveError = ref(false)

// Linking to a matter.
const matters = ref<Matter[]>([])
const showLink = ref(false)
const linkMatter = ref('')
const linking = ref(false)
const linkedTo = ref('')
const linkError = ref('')

const typeLabel: Record<string, string> = { decision: 'Karar', legislation: 'Mevzuat' }
const FINALITY: Record<string, string> = { 'KESİNLEŞTİ': 'Kesinleşti', 'KESİNLEŞMEDİ': 'Kesinleşmedi' }

const backLink = computed(() =>
  doc.value?.doc_type === 'legislation'
    ? { to: '/mevzuat', label: '← Mevzuat aramasına dön' }
    : { to: '/arama', label: '← Karar aramasına dön' },
)

const passageMark = ref<HTMLElement | null>(null)

// LLM tarafından çıkarılmış metin içindeki atıflar (cache'li, 30 dakika).
const references = ref<DocumentReference[]>([])
const referencesLoading = ref(false)

// Sağ panel: dar şerit (collapsed) → açılınca liste → seçilen referans belgesi.
//   'list'    = referans listesi
//   'loading' = referans belgesi yükleniyor
//   'document' = referans belgesi gösteriliyor
const panelExpanded = ref(false)
const panelMode = ref<'list' | 'loading' | 'document'>('list')
const panelDoc = ref<DocumentDetail | null>(null)
const panelError = ref('')
const panelSummarizing = ref(false)
const panelSummaryError = ref('')

// Panel genişliği: sürükleyerek değiştirilebilir, tercih localStorage'da saklanır.
const PANEL_WIDTH_KEY = 'lawintel_panel_width'
const PANEL_MIN_WIDTH = 360
const PANEL_MAX_WIDTH = 1200
const PANEL_DEFAULT_WIDTH = 560
const panelWidth = ref(PANEL_DEFAULT_WIDTH)

function clampPanelWidth(px: number): number {
  const viewportLimit = Math.max(PANEL_MIN_WIDTH, (window.innerWidth || 1200) - 360)
  const max = Math.min(PANEL_MAX_WIDTH, viewportLimit)
  return Math.max(PANEL_MIN_WIDTH, Math.min(max, Math.round(px)))
}

function loadPanelWidth() {
  const raw = localStorage.getItem(PANEL_WIDTH_KEY)
  if (raw) panelWidth.value = clampPanelWidth(Number(raw) || PANEL_DEFAULT_WIDTH)
}

function savePanelWidth() {
  localStorage.setItem(PANEL_WIDTH_KEY, String(panelWidth.value))
}

// Sürükleme durumu.
let resizing = false
let dragStartX = 0
let dragStartWidth = 0

function startResize(event: PointerEvent) {
  resizing = true
  dragStartX = event.clientX
  dragStartWidth = panelWidth.value
  ;(event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId)
  window.addEventListener('pointermove', onResize)
  window.addEventListener('pointerup', stopResize, { once: true })
  event.preventDefault()
}

function onResize(event: PointerEvent) {
  if (!resizing) return
  // Panel sağa yaslı olduğu için sola sürüklemek genişletir.
  panelWidth.value = clampPanelWidth(dragStartWidth - (event.clientX - dragStartX))
}

function stopResize() {
  if (!resizing) return
  resizing = false
  window.removeEventListener('pointermove', onResize)
  savePanelWidth()
}

// Klavye ile de boyutlandırma (ok tuşları).
function resizeWithKeyboard(event: KeyboardEvent) {
  const step = event.shiftKey ? 80 : 24
  if (event.key === 'ArrowLeft') panelWidth.value = clampPanelWidth(panelWidth.value + step)
  else if (event.key === 'ArrowRight') panelWidth.value = clampPanelWidth(panelWidth.value - step)
  else return
  event.preventDefault()
  savePanelWidth()
}

// Ana içerik, panel açıkken sola kayar; daraltılınca viewport tam ortasına döner.
const wideViewport = ref(typeof window !== 'undefined' ? window.innerWidth >= 640 : true)
function updateViewport() {
  wideViewport.value = window.innerWidth >= 640
}

const PANEL_COLLAPSED_WIDTH = 3.5 * 16 // 56px

const mainContentStyle = computed(() => {
  // Panel kapalıyken hiçbir sağ margin yok: içerik eski halinde tam ortada kalır.
  if (!panelExpanded.value || !wideViewport.value) return { marginRight: '0px' }
  // Panel açıkken: panel genişliği + küçük boşluk kadar sağa margin, içerik sola kayar.
  return { marginRight: `${panelWidth.value + 40}px` }
})

const panelStyle = computed(() => ({
  width: panelExpanded.value ? `${panelWidth.value}px` : `${PANEL_COLLAPSED_WIDTH}px`,
}))

const textParts = computed(() => {
  const text = doc.value?.full_text ?? ''
  const match = /^(\d+)-(\d+)$/.exec(String(route.query.p ?? ''))
  if (!match) return { before: text, cited: '', after: '' }
  const start = Math.min(Number(match[1]), text.length)
  const end = Math.min(Math.max(Number(match[2]), start), text.length)
  return { before: text.slice(0, start), cited: text.slice(start, end), after: text.slice(end) }
})

async function load() {
  loading.value = true
  doc.value = null
  references.value = []
  similar.value = []
  saved.value = false
  saveError.value = false
  showSave.value = false
  showLink.value = false
  linkedTo.value = ''
  summaryError.value = ''
  // Panel her karar açılışında dar (collapsed) başlar.
  panelExpanded.value = false
  panelMode.value = 'list'
  panelDoc.value = null
  panelError.value = ''
  panelSummarizing.value = false
  panelSummaryError.value = ''
  try {
    doc.value = await getDocument(props.id)
  } finally {
    loading.value = false
  }
  await nextTick()
  passageMark.value?.scrollIntoView({ block: 'center' })
  listSimilarDocuments(props.id)
    .then((found) => {
      similar.value = found.results
      similarAvailable.value = found.available
    })
    .catch(() => {
      similar.value = []
    })
  // Atıflar karardan sonra, ayrı olarak aranır.
  loadReferences()
}

function mergeReferences(incoming: DocumentReference[]) {
  const seen = new Set(references.value.map((r) => `${r.type}|${r.text}`))
  const added = incoming.filter((r) => {
    const key = `${r.type}|${r.text}`
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
  if (added.length) references.value = [...references.value, ...added]
}

async function loadReferences() {
  if (!doc.value) return
  const docId = doc.value.id
  references.value = []
  referencesLoading.value = true
  try {
    const first = await getDocumentReferences(docId, 0)
    if (doc.value?.id !== docId) return
    mergeReferences(first.references)
    if (first.total_chunks > 1) {
      await Promise.all(
        Array.from({ length: first.total_chunks - 1 }, (_, i) =>
          getDocumentReferences(docId, i + 1)
            .then((res) => {
              if (doc.value?.id === docId) mergeReferences(res.references)
            })
            .catch(() => {}),
        ),
      )
    }
  } catch {
    // keep any references already loaded
  } finally {
    if (doc.value?.id === docId) referencesLoading.value = false
  }
}

// Referansa tıklandığında panel açılır: önce yükleniyor, sonra referans belgesi.
async function openPanelDocument(reference: DocumentReference) {
  panelExpanded.value = true
  panelMode.value = 'loading'
  panelDoc.value = null
  panelError.value = ''
  try {
    const result = await searchDocuments({
      q: reference.query,
      doc_type: reference.type === 'legislation' ? 'legislation' : 'decision',
      page: 1,
    })
    if (!result.results.length) {
      panelError.value = 'Bu referans için eşleşen belge bulunamadı.'
      panelMode.value = 'list'
      return
    }
    const found = await getDocument(result.results[0].id)
    panelDoc.value = found
    panelMode.value = 'document'
  } catch {
    panelError.value = 'Referans belgesi getirilemedi.'
    panelMode.value = 'list'
  }
}

// Panel içinde referans listesine dön.
function backToList() {
  panelMode.value = 'list'
  panelDoc.value = null
  panelError.value = ''
}

// Paneli dar şeride geri çek.
function collapsePanel() {
  panelExpanded.value = false
  panelMode.value = 'list'
  panelDoc.value = null
  panelError.value = ''
}

// Panel içindeki referans belgesi için Yapay zeka özeti.
async function summarizePanelDoc() {
  if (!panelDoc.value) return
  panelSummarizing.value = true
  panelSummaryError.value = ''
  try {
    Object.assign(panelDoc.value, await summarizeDocument(panelDoc.value.id))
  } catch (err) {
    panelSummaryError.value =
      (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? 'Özet oluşturulamadı.'
  } finally {
    panelSummarizing.value = false
  }
}

// Referans belgesini tam sayfa olarak aç (ana karar sayfası gibi).
function openDocumentInNewPage(id: string) {
  router.push({ name: 'document-detail', params: { id } })
}

// Metin içinde geçen atıf ifadelerini tıklanabilir parçalara böler.
const linkedTextParts = computed(() => {
  const text = doc.value?.full_text ?? ''
  const refs = references.value
  if (!refs.length) return [{ text }]

  const sortedRefs = [...refs].sort((a, b) => b.text.length - a.text.length)

  const matches: { start: number; end: number; ref: DocumentReference }[] = []
  for (const ref of sortedRefs) {
    const searchText = ref.text.trim()
    if (!searchText || searchText.length < 3) continue
    let idx = 0
    while ((idx = text.indexOf(searchText, idx)) !== -1) {
      matches.push({ start: idx, end: idx + searchText.length, ref })
      idx += searchText.length
    }
  }

  if (!matches.length) return [{ text }]

  matches.sort((a, b) => a.start - b.start)

  const parts: { text: string; ref?: DocumentReference }[] = []
  let cursor = 0
  for (const m of matches) {
    if (m.start < cursor) continue
    if (m.start > cursor) {
      parts.push({ text: text.slice(cursor, m.start) })
    }
    parts.push({
      text: text.slice(m.start, m.end),
      ref: m.ref,
    })
    cursor = m.end
  }
  if (cursor < text.length) {
    parts.push({ text: text.slice(cursor) })
  }
  return parts
})

async function summarize() {
  if (!doc.value) return
  summarizing.value = true
  summaryError.value = ''
  try {
    Object.assign(doc.value, await summarizeDocument(doc.value.id))
  } catch (err) {
    summaryError.value =
      (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? 'Özet oluşturulamadı.'
  } finally {
    summarizing.value = false
  }
}

async function askAboutThis() {
  if (!doc.value) return
  startingChat.value = true
  try {
    const session = await createSession(doc.value.id)
    router.push({ name: 'chat', params: { id: session.id } })
  } finally {
    startingChat.value = false
  }
}

async function openSave() {
  showSave.value = !showSave.value
  showLink.value = false
  if (showSave.value && folders.value.length === 0) folders.value = await practiceApi.listFolders()
}

async function addToLibrary() {
  if (!doc.value || saving.value) return
  saving.value = true
  saveError.value = false
  try {
    await practiceApi.saveToLibrary(doc.value.id, {
      folder: saveFolder.value || null,
      note: saveNote.value.trim(),
      tags: saveTags.value.split(',').map((t) => t.trim().replace(/^#/, '')).filter(Boolean),
    })
    saved.value = true
    showSave.value = false
  } catch {
    saveError.value = true
  } finally {
    saving.value = false
  }
}

async function openLink() {
  showLink.value = !showLink.value
  showSave.value = false
  if (showLink.value && matters.value.length === 0) matters.value = await practiceApi.listMatters()
}

async function addToMatter() {
  const matter = matters.value.find((m) => m.id === linkMatter.value)
  if (!doc.value || !matter) return
  linking.value = true
  linkError.value = ''
  try {
    await practiceApi.linkDocumentToMatter(matter.id, doc.value.id)
    linkedTo.value = matter.title
    showLink.value = false
  } catch {
    linkError.value = 'Dosyaya eklenemedi.'
  } finally {
    linking.value = false
  }
}

onMounted(() => {
  load()
  loadPanelWidth()
  updateViewport()
  window.addEventListener('resize', updateViewport)
})

onUnmounted(() => {
  window.removeEventListener('resize', updateViewport)
  window.removeEventListener('pointermove', onResize)
})

watch(() => props.id, load)
</script>

<template>
  <div class="relative">
    <!-- Ana içerik: panel açıkken sola kayar, kapalıyken eski (ortalanmış) yerine döner. -->
    <div
      class="px-4 py-8 transition-all duration-300 ease-in-out"
      :style="mainContentStyle"
    >
      <div class="mx-auto max-w-3xl">
      <router-link :to="backLink.to" class="mb-4 inline-block text-sm" style="color: var(--color-primary)">
        {{ backLink.label }}
      </router-link>

      <!-- Atıflar aranırken sayfada küçük bir bilgi satırı. -->
      <p
        v-if="referencesLoading"
        class="mb-4 text-xs"
        style="color: var(--color-text-muted)"
        data-testid="references-loading"
      >
        Atıflar aranıyor…
      </p>

      <div v-if="loading" class="mb-4 text-xs" style="color: var(--color-text-muted)">Yükleniyor…</div>

      <template v-if="doc">
        <div class="mb-2 flex flex-wrap items-center gap-2 text-xs">
          <span class="rounded-full px-2 py-0.5 font-medium" style="background: var(--color-accent); color: white">
            {{ typeLabel[doc.doc_type] ?? doc.doc_type }}
          </span>
          <span style="color: var(--color-text-muted)">{{ doc.source_name }}</span>
          <span v-if="doc.court_chamber" style="color: var(--color-text-muted)">· {{ doc.court_chamber }}</span>
          <span v-if="doc.decision_date" style="color: var(--color-text-muted)">· {{ doc.decision_date }}</span>
          <span v-if="doc.esas_no" style="color: var(--color-text-muted)">· E.{{ doc.esas_no }}</span>
          <span v-if="doc.karar_no" style="color: var(--color-text-muted)">K.{{ doc.karar_no }}</span>
          <span
            v-if="doc.finality"
            class="rounded-full border px-2 py-0.5"
            style="border-color: var(--color-border); color: var(--color-text-muted)"
            :title="`Kaynağın bildirdiği durum (${new Date(doc.fetched_at).toLocaleDateString('tr-TR')} itibarıyla). Güncel durumu kaynaktan doğrulayın.`"
          >
            {{ FINALITY[doc.finality] ?? doc.finality }}
          </span>
        </div>

        <h1 class="mb-3 text-xl font-semibold">{{ doc.title }}</h1>

        <DocumentFacts :facts="doc.facts ?? {}" :quality-issues="doc.quality_issues ?? []" :doc-type="doc.doc_type" />

        <div class="mb-4 flex flex-wrap gap-2">
          <button
            :disabled="startingChat"
            class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60"
            style="background: var(--color-primary); color: var(--color-primary-contrast)"
            @click="askAboutThis"
          >
            {{ startingChat ? 'Başlatılıyor…' : '💬 Bu belge hakkında soru sor' }}
          </button>
          <button
            :disabled="saved"
            class="rounded-lg border px-3 py-2 text-sm font-medium disabled:opacity-60"
            style="border-color: var(--color-border)"
            :aria-expanded="showSave"
            @click="openSave"
          >
            {{ saved ? '✓ Kaydedildi' : '📚 Kütüphaneye ekle' }}
          </button>
          <button
            class="rounded-lg border px-3 py-2 text-sm font-medium"
            style="border-color: var(--color-border)"
            :aria-expanded="showLink"
            @click="openLink"
          >
            🗂️ Dosyaya ekle
          </button>
          <a
            v-if="doc.url"
            :href="doc.url" target="_blank" rel="noopener noreferrer"
            class="rounded-lg border px-3 py-2 text-sm font-medium"
            style="border-color: var(--color-border)"
          >
            Kaynağında aç ↗
          </a>
        </div>

        <form
          v-if="showSave"
          class="mb-4 space-y-2 rounded-xl border p-4 text-sm"
          style="border-color: var(--color-border); background: var(--color-surface)"
          @submit.prevent="addToLibrary"
        >
          <div>
            <label for="save-folder" class="mb-1 block text-xs font-medium">Klasör</label>
            <select
              id="save-folder" v-model="saveFolder"
              class="w-full rounded-lg border px-2 py-1.5"
              style="border-color: var(--color-border); background: var(--color-bg)"
            >
              <option value="">Klasörsüz</option>
              <option v-for="f in folders" :key="f.id" :value="f.id">{{ f.name }}</option>
            </select>
          </div>
          <div>
            <label for="save-note" class="mb-1 block text-xs font-medium">Not</label>
            <textarea
              id="save-note" v-model="saveNote" rows="2"
              class="w-full rounded-lg border px-2 py-1.5"
              style="border-color: var(--color-border); background: var(--color-bg)"
            />
          </div>
          <div>
            <label for="save-tags" class="mb-1 block text-xs font-medium">Etiketler (virgülle ayırın)</label>
            <input
              id="save-tags" v-model="saveTags"
              class="w-full rounded-lg border px-2 py-1.5"
              style="border-color: var(--color-border); background: var(--color-bg)"
            />
          </div>
          <button
            type="submit" :disabled="saving"
            class="rounded-lg px-3 py-1.5 font-medium disabled:opacity-60"
            style="background: var(--color-primary); color: var(--color-primary-contrast)"
          >
            {{ saving ? 'Kaydediliyor…' : 'Kaydet' }}
          </button>
          <span v-if="saveError" class="ml-2 text-xs" style="color: var(--color-danger)" role="alert">Kaydedilemedi — tekrar deneyin.</span>
        </form>

        <form
          v-if="showLink"
          class="mb-4 flex flex-wrap items-end gap-2 rounded-xl border p-4 text-sm"
          style="border-color: var(--color-border); background: var(--color-surface)"
          @submit.prevent="addToMatter"
        >
          <div class="min-w-0 flex-1">
            <label for="link-matter" class="mb-1 block text-xs font-medium">Hangi dosyaya?</label>
            <select
              id="link-matter" v-model="linkMatter" required
              class="w-full rounded-lg border px-2 py-1.5"
              style="border-color: var(--color-border); background: var(--color-bg)"
            >
              <option value="" disabled>Dosya seçin</option>
              <option v-for="m in matters" :key="m.id" :value="m.id">{{ m.title }}</option>
            </select>
          </div>
          <button
            type="submit" :disabled="linking || !linkMatter"
            class="rounded-lg px-3 py-1.5 font-medium disabled:opacity-60"
            style="background: var(--color-primary); color: var(--color-primary-contrast)"
          >
            Ekle
          </button>
          <p v-if="matters.length === 0" class="w-full text-xs" style="color: var(--color-text-muted)">
            Henüz dosyanız yok; önce Dosyalarım sayfasından bir dosya oluşturun.
          </p>
          <p v-if="linkError" class="w-full text-xs" style="color: var(--color-danger)" role="alert">{{ linkError }}</p>
        </form>
        <p v-if="linkedTo" class="mb-4 text-sm" style="color: var(--color-accent)" role="status">
          ✓ "{{ linkedTo }}" dosyasına eklendi.
        </p>

        <!-- AI summary: generated on request, then stored for everyone. -->
        <section
          class="mb-6 rounded-xl border p-4 text-sm"
          style="border-color: var(--color-border); background: var(--color-surface)"
          data-testid="document-summary"
        >
          <template v-if="doc.summary_generated_at">
            <h2 class="mb-1 text-sm font-semibold">
              Özet
              <span class="ml-1 text-xs font-normal" style="color: var(--color-text-muted)">
                yapay zekâ tarafından yazıldı — karar yerine geçmez, metni okuyun
              </span>
            </h2>
            <p class="whitespace-pre-line">{{ doc.summary }}</p>
            <dl v-if="doc.dispute_subject || doc.outcome" class="mt-2 space-y-1">
              <div v-if="doc.dispute_subject">
                <dt class="inline font-medium">Uyuşmazlık: </dt><dd class="inline">{{ doc.dispute_subject }}</dd>
              </div>
              <div v-if="doc.outcome">
                <dt class="inline font-medium">Sonuç: </dt><dd class="inline">{{ doc.outcome }}</dd>
              </div>
            </dl>
            <p v-if="doc.summary_flags.length" class="mt-2 text-xs" style="color: #a15c00" role="alert">
              ⚠️ Özette geçen şu atıflar belgenin kendisinde bulunamadı: {{ doc.summary_flags.join(', ') }}
            </p>
          </template>
          <template v-else>
            <button
              class="rounded-lg border px-3 py-1.5 font-medium disabled:opacity-60"
              style="border-color: var(--color-border)"
              :disabled="summarizing || !auth.isSubscribed"
              :class="{ 'cursor-not-allowed': !auth.isSubscribed }"
              data-testid="summary-button"
              @click="summarize"
            >
              {{ summarizing ? 'Özet hazırlanıyor…' : '✨ Yapay zekâ özeti oluştur' }}
            </button>
            <SubscribeHint v-if="!auth.isSubscribed" />
            <span v-if="summaryError" class="ml-2 text-xs" style="color: var(--color-danger)" role="alert">{{ summaryError }}</span>
          </template>
        </section>

        <!-- Karar metni: metinde geçen atıflar tıklanabilir link olarak gösterilir. -->
        <div
          class="mb-6 whitespace-pre-line rounded-xl border p-5 text-sm leading-relaxed"
          style="border-color: var(--color-border); background: var(--color-surface)"
        >
          <template v-if="textParts.cited">
            {{ textParts.before }}<mark
              ref="passageMark"
              class="rounded px-0.5"
              style="background: #fde68a; color: inherit"
              data-testid="cited-passage"
            >{{ textParts.cited }}</mark>{{ textParts.after }}
          </template>
          <template v-else>
            <span
              v-for="(part, i) in linkedTextParts"
              :key="i"
              class="inline"
            >
              <span
                v-if="part.ref"
                class="underline underline-offset-1 hover:no-underline transition-colors cursor-pointer"
                style="color: var(--color-primary)"
                @click.prevent="openPanelDocument(part.ref)"
              >
                {{ part.text }}
              </span>
              <template v-else>{{ part.text }}</template>
            </span>
          </template>
        </div>

        <div v-if="doc.articles.length" class="mb-6">
          <h2 class="mb-2 text-sm font-semibold">Maddeler</h2>
          <div
            v-for="a in doc.articles"
            :key="a.id"
            class="mb-2 rounded-lg border p-3 text-sm"
            style="border-color: var(--color-border)"
          >
            <span class="font-medium">md. {{ a.article_no }}</span> — {{ a.text }}
          </div>
        </div>

        <div v-if="doc.citations_out.length" class="mb-6">
          <h2 class="mb-2 text-sm font-semibold">Atıf Yapılan Kaynaklar</h2>
          <ul class="space-y-1 text-sm">
            <li v-for="c in doc.citations_out" :key="c.id">
              <router-link
                v-if="c.to_document"
                :to="{ name: 'document-detail', params: { id: c.to_document } }"
                style="color: var(--color-primary)"
              >
                {{ c.to_document_title }}
              </router-link>
              <span v-else-if="c.to_article_ref">{{ c.to_article_ref }}</span>
            </li>
          </ul>
        </div>

        <section v-if="similar.length" data-testid="similar-documents">
          <h2 class="mb-2 text-sm font-semibold">
            Benzer {{ doc.doc_type === 'legislation' ? 'mevzuat' : 'kararlar' }}
            <span class="ml-1 text-xs font-normal" style="color: var(--color-text-muted)">anlamca yakın olanlar</span>
          </h2>
          <div class="space-y-3">
            <DocumentCard v-for="s in similar" :key="s.id" :doc="s" />
          </div>
        </section>
      </template>
      </div>
    </div>

    <!-- Sağ panel: collapsed = dar şerit, expanded = kullanıcı tarafından boyutlandırılabilir. -->
    <aside
      class="fixed inset-y-0 right-0 z-40 border-l transition-all duration-300 ease-in-out"
      :style="{ ...panelStyle, borderColor: 'var(--color-border)', background: 'var(--color-surface)' }"
      data-testid="references-panel"
    >
      <!-- Genişlik tutamağı: sürükleyerek paneli yeniden boyutlandır. -->
      <div
        v-if="panelExpanded"
        class="absolute inset-y-0 left-0 z-10 w-2 -translate-x-1/2 cursor-col-resize"
        role="separator"
        aria-orientation="vertical"
        aria-label="Panel genişliğini ayarla"
        tabindex="0"
        title="Sürükleyerek genişliği değiştirin"
        @pointerdown="startResize"
        @keydown="resizeWithKeyboard"
      />
      <!-- Collapsed: dikey şerit. -->
      <div v-if="!panelExpanded" class="flex h-full flex-col items-center gap-4 py-4">
        <button
          class="cursor-pointer rounded-md px-1 py-2 text-xs hover:bg-gray-100 transition-colors"
          style="color: var(--color-text-muted)"
          title="Atıfları aç"
          aria-label="Atıfları aç"
          @click="panelExpanded = true"
        >
          ‹
        </button>
        <button
          class="cursor-pointer text-xs font-semibold uppercase tracking-wider hover:opacity-80 transition-opacity"
          style="color: var(--color-text-muted); writing-mode: vertical-rl; letter-spacing: 0.08em"
          title="Atıflar panelini aç"
          aria-label="Atıflar panelini aç"
          @click="panelExpanded = true"
        >
          Atıflar
        </button>
        <span
          v-if="referencesLoading"
          class="text-[10px]"
          style="color: var(--color-accent)"
          title="Atıflar aranıyor"
        >
          ●
        </span>
        <span
          v-else-if="references.length"
          class="rounded-full px-1.5 py-0.5 text-[10px] font-semibold"
          style="background: var(--color-accent); color: white"
        >
          {{ references.length }}
        </span>
      </div>

      <!-- Expanded: başlık + içerik. -->
      <template v-else>
        <div class="flex items-center justify-between gap-2 border-b px-5 py-4">
          <button
            v-if="panelMode === 'document'"
            class="rounded-lg border px-3 py-1.5 text-xs font-medium shrink-0 hover:bg-gray-50 transition-colors"
            style="border-color: var(--color-border); color: var(--color-text-muted)"
            @click="backToList"
          >
            ← Geri
          </button>
          <button
            v-else
            class="cursor-pointer text-xs font-semibold uppercase tracking-wider hover:opacity-80 transition-opacity"
            style="color: var(--color-text-muted); letter-spacing: 0.05em"
            title="Atıflar panelini daralt"
            aria-label="Atıflar panelini daralt"
            @click="collapsePanel"
          >
            Atıflar
          </button>
          <span
            v-if="panelMode === 'document'"
            class="truncate text-xs"
            style="color: var(--color-text-muted)"
          >
            Referans Belgesi
          </span>
          <span
            v-else-if="referencesLoading"
            class="text-[10px]"
            style="color: var(--color-accent)"
          >
            ● aranıyor
          </span>
          <button
            class="ml-auto cursor-pointer rounded-md px-2 py-1 text-sm shrink-0 hover:bg-gray-100 transition-colors"
            style="color: var(--color-text-muted)"
            title="Paneli daralt"
            aria-label="Paneli daralt"
            @click="collapsePanel"
          >
            ›
          </button>
        </div>

        <div class="overflow-y-auto p-5" style="height: calc(100vh - 57px)">
          <!-- Referans belgesi yükleniyor. -->
          <div v-if="panelMode === 'loading'" class="py-24 text-center text-sm" style="color: var(--color-text-muted)">
            Yükleniyor…
          </div>

          <!-- Referans listesi modu. -->
          <div v-if="panelMode === 'list'">
            <div v-if="referencesLoading" class="mb-3 text-xs" style="color: var(--color-text-muted)">
              Atıflar aranıyor…
            </div>

            <div
              v-if="panelError"
              class="mb-3 rounded-lg border p-3 text-xs"
              style="background: #fee2e2; color: #991b1b; border-color: #fecaca"
            >
              {{ panelError }}
            </div>

            <h3
              v-if="!referencesLoading"
              class="mb-3 text-xs font-semibold uppercase tracking-wider"
              style="color: var(--color-text-muted); letter-spacing: 0.05em"
            >
              Karar metnindeki atıflar
            </h3>

            <!-- Her atıf kendi satırında, numaralı ve ayraç çizgili. -->
            <ol v-if="references.length" class="divide-y" style="border-color: var(--color-border)">
              <li v-for="(r, i) in references" :key="r.text + r.type + i">
                <button
                  class="flex w-full items-start gap-3 py-3 text-left transition-colors hover:bg-gray-50"
                  @click="openPanelDocument(r)"
                >
                  <span
                    class="mt-0.5 w-6 shrink-0 text-right text-xs font-semibold tabular-nums"
                    style="color: var(--color-text-muted)"
                  >
                    {{ i + 1 }}.
                  </span>
                  <span class="min-w-0 flex-1">
                    <span class="block text-sm font-medium leading-snug" style="color: var(--color-text)">
                      {{ r.text }}
                    </span>
                    <span class="mt-0.5 block text-[10px]" style="color: var(--color-text-muted)">
                      {{ r.type === 'legislation' ? 'Mevzuat' : 'Karar' }}
                    </span>
                  </span>
                </button>
              </li>
            </ol>

            <p v-else-if="!referencesLoading" class="text-xs" style="color: var(--color-text-muted)">
              Metinde atıf bulunamadı.
            </p>
          </div>

          <!-- Referans belgesi modu. -->
          <template v-if="panelMode === 'document' && panelDoc">
            <div class="mb-3 flex flex-wrap items-center gap-2 text-[10px]">
              <span class="rounded-full px-2 py-0.5 font-medium" style="background: var(--color-accent); color: white">
                {{ typeLabel[panelDoc.doc_type] ?? panelDoc.doc_type }}
              </span>
              <span style="color: var(--color-text-muted)">{{ panelDoc.source_name }}</span>
              <span v-if="panelDoc.decision_date" style="color: var(--color-text-muted)">· {{ panelDoc.decision_date }}</span>
              <span v-if="panelDoc.esas_no" style="color: var(--color-text-muted)">· E.{{ panelDoc.esas_no }}</span>
              <span v-if="panelDoc.karar_no" style="color: var(--color-text-muted)">K.{{ panelDoc.karar_no }}</span>
            </div>

            <!-- Başlık ve "Aç" butonu aynı satırda. -->
            <div class="mb-3 flex items-start justify-between gap-3">
              <h1 class="min-w-0 flex-1 break-words text-sm font-semibold leading-tight">
                {{ panelDoc.title }}
              </h1>
              <button
                class="shrink-0 cursor-pointer rounded-lg px-3 py-1.5 text-[10px] font-medium transition-opacity hover:opacity-90"
                style="background: var(--color-primary); color: var(--color-primary-contrast)"
                title="Tam sayfa olarak görüntüle"
                @click="openDocumentInNewPage(panelDoc.id)"
              >
                Aç
              </button>
            </div>

            <!-- AI summary for reference document. -->
            <section
              class="mb-3 rounded-lg border p-3 text-xs"
              style="border-color: var(--color-border); background: var(--color-bg)"
            >
              <template v-if="panelDoc.summary_generated_at">
                <h2 class="mb-1 text-[10px] font-semibold uppercase tracking-wider" style="color: var(--color-text-muted)">Özet</h2>
                <p class="whitespace-pre-line text-sm">{{ panelDoc.summary }}</p>
              </template>
              <template v-else>
                <button
                  class="w-full rounded-lg border px-3 py-1.5 text-[10px] font-medium disabled:opacity-60"
                  style="border-color: var(--color-border)"
                  :disabled="panelSummarizing || !auth.isSubscribed"
                  :class="{ 'cursor-not-allowed': !auth.isSubscribed }"
                  @click="summarizePanelDoc"
                >
                  {{ panelSummarizing ? 'Hazırlanıyor…' : '✨ Yapay zeka özeti oluştur' }}
                </button>
                <SubscribeHint v-if="!auth.isSubscribed" small />
                <span v-if="panelSummaryError" class="ml-1 text-[10px]" style="color: var(--color-danger)" role="alert">{{ panelSummaryError }}</span>
              </template>
            </section>

            <!-- Referans belgesinin tam metni (yükseklik sınırı yok). -->
            <div
              class="mb-4 whitespace-pre-line rounded-lg border p-4 text-[15px] leading-relaxed"
              style="border-color: var(--color-border); background: var(--color-bg)"
            >
              {{ panelDoc.full_text }}
            </div>

            <div v-if="panelDoc.articles.length" class="mb-4">
              <h2 class="mb-1 text-[10px] font-semibold uppercase tracking-wider" style="color: var(--color-text-muted)">Maddeler</h2>
              <div
                v-for="a in panelDoc.articles"
                :key="a.id"
                class="mb-1 rounded-lg border p-2 text-[10px]"
                style="border-color: var(--color-border)"
              >
                <span class="font-medium">md. {{ a.article_no }}</span> — {{ a.text }}
              </div>
            </div>
          </template>
        </div>
      </template>
    </aside>
  </div>
</template>
