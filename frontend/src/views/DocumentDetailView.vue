<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { createSession } from '@/api/chat'
import { getDocument, listSimilarDocuments, summarizeDocument } from '@/api/documents'
import * as practiceApi from '@/api/practice'
import type { DocumentDetail, DocumentListItem, Folder, Matter } from '@/api/types'
import DocumentCard from '@/components/DocumentCard.vue'
import DocumentFacts from '@/components/DocumentFacts.vue'

const props = defineProps<{ id: string }>()
const router = useRouter()
const route = useRoute()

const doc = ref<DocumentDetail | null>(null)
const loading = ref(true)
const startingChat = ref(false)

// AI summary.
const summarizing = ref(false)
const summaryError = ref('')

// Similar decisions.
const similar = ref<DocumentListItem[]>([])
const similarAvailable = ref(true)

// Saving to the library, with an optional folder, note and tags.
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

// Karar and mevzuat have separate search pages; go back to the one this
// document belongs to. Until the document has loaded, default to karar.
const backLink = computed(() =>
  doc.value?.doc_type === 'legislation'
    ? { to: '/mevzuat', label: '← Mevzuat aramasına dön' }
    : { to: '/arama', label: '← Karar aramasına dön' },
)

// A chat answer links here with ?p=start-end, the character range of the
// passage it cited. The text is then shown in three parts so that range
// can be highlighted and scrolled to.
const passageMark = ref<HTMLElement | null>(null)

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
  similar.value = []
  saved.value = false
  saveError.value = false
  showSave.value = false
  showLink.value = false
  linkedTo.value = ''
  summaryError.value = ''
  try {
    doc.value = await getDocument(props.id)
  } finally {
    loading.value = false
  }
  await nextTick()
  passageMark.value?.scrollIntoView({ block: 'center' })
  // Not needed to read the document, so not awaited before showing it.
  listSimilarDocuments(props.id)
    .then((found) => {
      similar.value = found.results
      similarAvailable.value = found.available
    })
    .catch(() => {
      similar.value = []
    })
}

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

onMounted(load)
watch(() => props.id, load)
</script>

<template>
  <div class="mx-auto max-w-3xl px-4 py-8 sm:px-6">
    <router-link :to="backLink.to" class="mb-4 inline-block text-sm" style="color: var(--color-primary)">
      {{ backLink.label }}
    </router-link>

    <div v-if="loading" class="py-10 text-center" style="color: var(--color-text-muted)">Yükleniyor…</div>

    <template v-else-if="doc">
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
            :disabled="summarizing"
            @click="summarize"
          >
            {{ summarizing ? 'Özet hazırlanıyor…' : '✨ Yapay zekâ özeti oluştur' }}
          </button>
          <span v-if="summaryError" class="ml-2 text-xs" style="color: var(--color-danger)" role="alert">{{ summaryError }}</span>
        </template>
      </section>

      <div
        class="mb-6 whitespace-pre-line rounded-xl border p-5 text-sm leading-relaxed"
        style="border-color: var(--color-border); background: var(--color-surface)"
      >
        {{ textParts.before }}<mark
          v-if="textParts.cited"
          ref="passageMark"
          class="rounded px-0.5"
          style="background: #fde68a; color: inherit"
          data-testid="cited-passage"
        >{{ textParts.cited }}</mark>{{ textParts.after }}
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
</template>
