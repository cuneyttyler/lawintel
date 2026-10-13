<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { createSession } from '@/api/chat'
import { getDocument } from '@/api/documents'
import { saveToLibrary } from '@/api/practice'
import type { DocumentDetail } from '@/api/types'

const props = defineProps<{ id: string }>()
const router = useRouter()
const route = useRoute()

const doc = ref<DocumentDetail | null>(null)
const loading = ref(true)
const startingChat = ref(false)
const saving = ref(false)
const saved = ref(false)
const saveError = ref(false)

const typeLabel: Record<string, string> = { decision: 'Karar', legislation: 'Mevzuat' }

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
  try {
    doc.value = await getDocument(props.id)
  } finally {
    loading.value = false
  }
  await nextTick()
  passageMark.value?.scrollIntoView({ block: 'center' })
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

async function addToLibrary() {
  if (!doc.value || saving.value) return
  saving.value = true
  saveError.value = false
  try {
    await saveToLibrary(doc.value.id)
    saved.value = true
  } catch {
    saveError.value = true
  } finally {
    saving.value = false
  }
}

onMounted(load)
watch(() => props.id, () => {
  saved.value = false
  saveError.value = false
  load()
})
</script>

<template>
  <div class="mx-auto max-w-3xl px-6 py-8">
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
      </div>

      <div class="mb-4 flex items-start justify-between gap-4">
        <h1 class="text-xl font-semibold">{{ doc.title }}</h1>
        <div class="flex shrink-0 gap-2">
          <button
            :disabled="saving || saved"
            class="rounded-lg border px-3 py-2 text-sm font-medium disabled:opacity-60"
            style="border-color: var(--color-border)"
            @click="addToLibrary"
          >
            {{ saved ? '✓ Kaydedildi' : saving ? '…' : saveError ? 'Kaydedilemedi — tekrar dene' : '📚 Kütüphaneye ekle' }}
          </button>
          <button
            :disabled="startingChat"
            class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60"
            style="background: var(--color-primary); color: var(--color-primary-contrast)"
            @click="askAboutThis"
          >
            {{ startingChat ? 'Başlatılıyor…' : '💬 Bu belge hakkında soru sor' }}
          </button>
        </div>
      </div>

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

      <div v-if="doc.citations_out.length">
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
    </template>
  </div>
</template>
