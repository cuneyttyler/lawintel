<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import * as practiceApi from '@/api/practice'
import type { Draft, DraftedSection, PrecedentSuggestion } from '@/api/types'

const props = defineProps<{ id: string }>()
const router = useRouter()

const draft = ref<Draft | null>(null)
const title = ref('')
const body = ref('')
const loading = ref(true)
const editor = ref<HTMLTextAreaElement | null>(null)

// 'saved' | 'dirty' (typed, not yet sent) | 'saving' | 'error'
const saveState = ref<'saved' | 'dirty' | 'saving' | 'error'>('saved')
let saveTimer: ReturnType<typeof setTimeout> | null = null

// Precedent suggestions.
const precedentQuery = ref('')
const precedents = ref<PrecedentSuggestion[] | null>(null)
const searching = ref(false)

// AI-written section.
const facts = ref('')
const request = ref('')
const section = ref<DraftedSection | null>(null)
const drafting = ref(false)
const sectionError = ref('')

async function load() {
  loading.value = true
  try {
    draft.value = await practiceApi.getDraft(props.id)
    title.value = draft.value.title
    body.value = draft.value.body
    facts.value = draft.value.values.aciklama ?? ''
    request.value = draft.value.values.talep_sonuc ?? ''
    precedentQuery.value = draft.value.values.konu ?? ''
    saveState.value = 'saved'
  } catch {
    router.replace({ name: 'drafts' })
  } finally {
    loading.value = false
  }
}

async function save() {
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = null
  if (!draft.value || saveState.value === 'saved') return
  saveState.value = 'saving'
  const sent = { title: title.value.trim() || draft.value.title, body: body.value }
  try {
    draft.value = await practiceApi.updateDraft(draft.value.id, sent)
    // Only "saved" if nothing was typed while the request was in flight.
    saveState.value = sent.body === body.value && sent.title === (title.value.trim() || draft.value.title) ? 'saved' : 'dirty'
    if (saveState.value === 'dirty') scheduleSave()
  } catch {
    saveState.value = 'error'
  }
}

function scheduleSave() {
  saveState.value = 'dirty'
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(save, 1200)
}

watch([title, body], () => {
  if (!loading.value && draft.value && (title.value !== draft.value.title || body.value !== draft.value.body)) scheduleSave()
})

/** Puts `text` where the cursor is in the editor, or at the end if the editor has not been focused. */
function insert(text: string) {
  const el = editor.value
  const at = el && document.activeElement === el ? el.selectionStart : body.value.length
  const before = body.value.slice(0, at)
  const gap = before && !before.endsWith('\n') ? '\n' : ''
  body.value = `${before}${gap}${text}\n${body.value.slice(at)}`
}

async function searchPrecedents() {
  if (!precedentQuery.value.trim()) return
  searching.value = true
  try {
    precedents.value = await practiceApi.suggestPrecedents(precedentQuery.value.trim())
  } finally {
    searching.value = false
  }
}

async function writeSection() {
  drafting.value = true
  sectionError.value = ''
  section.value = null
  try {
    section.value = await practiceApi.draftSection(facts.value, request.value)
  } catch (err) {
    const data = (err as { response?: { data?: { detail?: string; facts?: string[] } } })?.response?.data
    sectionError.value = data?.detail ?? data?.facts?.[0] ?? 'Bölüm yazılamadı.'
  } finally {
    drafting.value = false
  }
}

async function download(type: 'docx' | 'udf') {
  await save()
  await practiceApi.exportDraft(props.id, type, title.value.trim() || 'dilekce')
}

async function print() {
  await save()
  window.print()
}

const SAVE_LABELS = { saved: '✓ Kaydedildi', dirty: 'Kaydedilmemiş değişiklikler…', saving: 'Kaydediliyor…', error: '⚠️ Kaydedilemedi' }

onMounted(load)
// Leaving the page must not lose the last second of typing.
onBeforeUnmount(save)
</script>

<template>
  <div class="mx-auto max-w-6xl px-4 py-8 sm:px-6">
    <router-link to="/dilekceler" class="no-print mb-4 inline-block text-sm" style="color: var(--color-primary)">
      ← Dilekçelere dön
    </router-link>

    <div v-if="loading" class="py-10 text-center" style="color: var(--color-text-muted)">Yükleniyor…</div>

    <div v-else-if="draft" class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
      <div class="min-w-0">
        <div class="no-print mb-3 flex flex-wrap items-center gap-2">
          <input
            v-model="title"
            aria-label="Taslağın adı"
            class="min-w-0 flex-1 rounded-lg border px-3 py-2 text-base font-semibold"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
          <span
            class="text-xs" role="status" data-testid="save-state"
            :style="`color: ${saveState === 'error' ? 'var(--color-danger)' : 'var(--color-text-muted)'}`"
          >
            {{ SAVE_LABELS[saveState] }}
          </span>
          <button v-if="saveState === 'error'" class="text-xs underline" style="color: var(--color-primary)" @click="save">
            Yeniden dene
          </button>
        </div>

        <div
          class="no-print mb-3 rounded-lg border px-3 py-2 text-xs"
          style="border-color: #a15c00; background: var(--color-bg)"
          role="note"
        >
          ⚠️ Bu bir taslaktır. İçindeki her olguyu, atfı ve talebi göndermeden önce kendiniz kontrol edin; sorumluluk
          imzalayan avukata aittir.
        </div>

        <textarea
          ref="editor"
          v-model="body"
          aria-label="Dilekçe metni"
          class="draft-body block w-full rounded-xl border p-5 font-serif text-sm leading-relaxed"
          style="border-color: var(--color-border); background: var(--color-surface); min-height: 60vh"
          spellcheck="false"
        />
        <!-- What is printed: a textarea prints only the part that is scrolled into view. -->
        <pre class="draft-print">{{ body }}</pre>

        <div class="no-print mt-3 flex flex-wrap gap-2">
          <button
            class="rounded-lg px-4 py-2 text-sm font-medium"
            style="background: var(--color-primary); color: var(--color-primary-contrast)"
            @click="download('docx')"
          >
            Word olarak indir
          </button>
          <button class="rounded-lg border px-4 py-2 text-sm font-medium" style="border-color: var(--color-border)" @click="print">
            Yazdır / PDF olarak kaydet
          </button>
          <button
            class="rounded-lg border px-4 py-2 text-sm font-medium" style="border-color: var(--color-border)"
            title="UDF çıktısı henüz UYAP Doküman Editörü'nde doğrulanmadı. Açılmazsa Word çıktısını kullanın."
            @click="download('udf')"
          >
            UDF olarak indir <span class="text-xs" style="color: var(--color-text-muted)">(deneysel)</span>
          </button>
        </div>
      </div>

      <aside class="no-print space-y-4">
        <section class="rounded-xl border p-4" style="border-color: var(--color-border); background: var(--color-surface)">
          <h2 class="mb-2 text-sm font-semibold">Emsal karar öner</h2>
          <form class="flex gap-2" @submit.prevent="searchPrecedents">
            <input
              v-model="precedentQuery"
              aria-label="Uyuşmazlığın konusu"
              placeholder="Uyuşmazlığın konusu"
              class="min-w-0 flex-1 rounded-lg border px-2 py-1.5 text-sm"
              style="border-color: var(--color-border); background: var(--color-bg)"
            />
            <button
              type="submit" :disabled="searching || !precedentQuery.trim()"
              class="rounded-lg border px-3 py-1.5 text-sm disabled:opacity-50" style="border-color: var(--color-border)"
            >
              Ara
            </button>
          </form>
          <p v-if="precedents && precedents.length === 0" class="mt-2 text-xs" style="color: var(--color-text-muted)">
            Dizinde ilgili bir karar bulunamadı.
          </p>
          <ul v-if="precedents?.length" class="mt-3 space-y-2">
            <li v-for="p in precedents" :key="p.id" class="rounded-lg border p-2 text-xs" style="border-color: var(--color-border)">
              <router-link
                :to="{ name: 'document-detail', params: { id: p.id } }" target="_blank"
                class="font-medium" style="color: var(--color-primary)"
              >
                {{ p.title }}
              </router-link>
              <p class="my-1" style="color: var(--color-text-muted)">{{ p.snippet }}</p>
              <button class="underline" style="color: var(--color-primary)" @click="insert(p.citation_line)">
                Atfı taslağa ekle
              </button>
            </li>
          </ul>
        </section>

        <section class="rounded-xl border p-4" style="border-color: var(--color-border); background: var(--color-surface)">
          <h2 class="mb-1 text-sm font-semibold">Açıklamalar bölümünü yapay zekâya yazdır</h2>
          <p class="mb-2 text-xs" style="color: var(--color-text-muted)">
            Olayı anlatın; dizindeki emsallere dayanan bir açıklamalar bölümü önerilir. Öneri taslağa siz
            ekleyene kadar girmez.
          </p>
          <label for="section-facts" class="mb-1 block text-xs font-medium">Olay özeti</label>
          <textarea
            id="section-facts" v-model="facts" rows="4"
            class="mb-2 w-full rounded-lg border px-2 py-1.5 text-sm"
            style="border-color: var(--color-border); background: var(--color-bg)"
          />
          <label for="section-request" class="mb-1 block text-xs font-medium">Talep</label>
          <input
            id="section-request" v-model="request"
            class="mb-2 w-full rounded-lg border px-2 py-1.5 text-sm"
            style="border-color: var(--color-border); background: var(--color-bg)"
          />
          <button
            class="rounded-lg border px-3 py-1.5 text-sm disabled:opacity-50" style="border-color: var(--color-border)"
            :disabled="drafting || facts.trim().length < 20"
            @click="writeSection"
          >
            {{ drafting ? 'Yazılıyor…' : '✨ Öneri yaz' }}
          </button>
          <p v-if="sectionError" class="mt-2 text-xs" style="color: var(--color-danger)" role="alert">{{ sectionError }}</p>

          <div v-if="section" class="mt-3" data-testid="drafted-section">
            <div
              v-if="section.verification.status === 'issues'"
              class="mb-2 rounded-lg border px-2 py-1.5 text-xs" style="border-color: #a15c00" role="alert"
            >
              <p class="font-semibold" style="color: #a15c00">⚠️ Önerideki bazı atıflar kaynaklarda bulunamadı:</p>
              <ul class="list-disc pl-4">
                <li v-for="(issue, i) in section.verification.issues" :key="i">
                  <strong>{{ issue.text }}:</strong> {{ issue.detail }}
                </li>
              </ul>
            </div>
            <p class="whitespace-pre-line rounded-lg border p-2 text-xs" style="border-color: var(--color-border)">{{ section.text }}</p>
            <p v-if="section.sources.length" class="mt-1 text-xs" style="color: var(--color-text-muted)">
              Verilen kaynaklar: {{ section.sources.map((s) => s.ref || s.title).join(' · ') }}
            </p>
            <p v-else class="mt-1 text-xs" style="color: var(--color-text-muted)">
              Dizinde ilgili kaynak bulunamadı; öneri emsal içermiyor.
            </p>
            <button class="mt-2 text-xs underline" style="color: var(--color-primary)" @click="insert(section.text)">
              Öneriyi taslağa ekle
            </button>
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>

<style>
/* Printing a draft prints the petition and nothing else: no navigation, no
   side panel, no page chrome. This is also how "save as PDF" works. */
@media print {
  .no-print,
  aside {
    display: none !important;
  }
  .draft-body {
    display: none !important;
  }
  .draft-print {
    display: block !important;
    white-space: pre-wrap;
    font-family: 'Times New Roman', Times, serif;
    font-size: 12pt;
    line-height: 1.5;
    color: #000;
  }
}

.draft-print {
  display: none;
}
</style>
