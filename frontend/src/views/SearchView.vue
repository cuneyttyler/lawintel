<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'

import { listChambers, streamSearch, type SearchStage } from '@/api/documents'
import { listSources } from '@/api/jurisdictions'
import type { DocumentListItem, Source } from '@/api/types'
import DocumentCard from '@/components/DocumentCard.vue'
import SearchProgressSteps from '@/components/SearchProgressSteps.vue'
import SourceFreshness from '@/components/SourceFreshness.vue'

// Karar Arama only (product.md §14.3 feedback #6) — mevzuat has its own
// view (MevzuatSearchView.vue) so this never mixes doc_type=legislation in.
const query = ref('')
const sourceKey = ref('')
const chamber = ref('')
const dateFrom = ref('')
const dateTo = ref('')
const esasNo = ref('')
const kararNo = ref('')
const sort = ref<'relevance' | 'newest'>('relevance')

const sources = ref<Source[]>([])
const chambers = ref<string[]>([])
const results = ref<DocumentListItem[]>([])
const count = ref(0)
const loading = ref(false)
const searched = ref(false)
const fallback = ref(false)
const deepSearchRan = ref(false)
const activeStage = ref<SearchStage | null>(null)

async function loadSources() {
  try {
    sources.value = (await listSources()).filter((s) => s.source_type === 'court_decision')
  } catch {
    sources.value = []
  }
}

async function loadChambers() {
  try {
    chambers.value = await listChambers(sourceKey.value || undefined)
  } catch {
    chambers.value = []
  }
}

async function runSearch() {
  loading.value = true
  searched.value = true
  activeStage.value = null
  await streamSearch(
    {
      q: query.value || undefined,
      doc_type: 'decision',
      source: sourceKey.value || undefined,
      chamber: chamber.value || undefined,
      date_from: dateFrom.value || undefined,
      date_to: dateTo.value || undefined,
      esas_no: esasNo.value || undefined,
      karar_no: kararNo.value || undefined,
      sort: sort.value,
    },
    {
      onProgress(stage) {
        activeStage.value = stage
      },
      onResults(docs, total, fb, deep) {
        results.value = docs
        count.value = total
        fallback.value = fb
        deepSearchRan.value = deep
      },
    },
  )
  loading.value = false
  activeStage.value = null
}

watch(sourceKey, loadChambers)

onMounted(() => {
  loadSources()
  loadChambers()
  runSearch()
})
</script>

<template>
  <div class="mx-auto max-w-4xl px-6 py-8">
    <h1 class="mb-1 text-2xl font-semibold">Karar Arama</h1>
    <p class="mb-6 text-sm" style="color: var(--color-text-muted)">
      Yargıtay, Danıştay ve Anayasa Mahkemesi kararları içinde arama yapın. Tam ifade araması için
      sorgunuzu tırnak içine alın: <code>"kira bedeli"</code>
    </p>

    <form class="mb-6 space-y-3" @submit.prevent="runSearch">
      <div class="flex gap-2">
        <input
          v-model="query"
          type="search"
          placeholder="Karar içinde ara…"
          class="flex-1 rounded-lg border px-4 py-2.5 outline-none focus:ring-2"
          style="border-color: var(--color-border); background: var(--color-surface)"
        />
        <button
          type="submit"
          class="rounded-lg px-5 py-2.5 font-medium"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
        >
          Ara
        </button>
      </div>

      <div class="flex flex-wrap items-center gap-2 text-sm">
        <select
          v-model="sourceKey"
          class="rounded-lg border px-3 py-1.5"
          style="border-color: var(--color-border); background: var(--color-surface)"
          @change="runSearch"
        >
          <option value="">Tüm mahkemeler</option>
          <option v-for="s in sources" :key="s.key" :value="s.key">{{ s.name }}</option>
        </select>
        <select
          v-model="chamber"
          class="rounded-lg border px-3 py-1.5"
          style="border-color: var(--color-border); background: var(--color-surface)"
          @change="runSearch"
        >
          <option value="">Tüm daireler</option>
          <option v-for="c in chambers" :key="c" :value="c">{{ c }}</option>
        </select>
        <input
          v-model="dateFrom"
          type="date"
          class="rounded-lg border px-3 py-1.5"
          style="border-color: var(--color-border); background: var(--color-surface)"
          @change="runSearch"
        />
        <span style="color: var(--color-text-muted)">–</span>
        <input
          v-model="dateTo"
          type="date"
          class="rounded-lg border px-3 py-1.5"
          style="border-color: var(--color-border); background: var(--color-surface)"
          @change="runSearch"
        />
        <div class="ml-auto flex overflow-hidden rounded-lg border" style="border-color: var(--color-border)">
          <button
            type="button"
            class="px-3 py-1.5"
            :style="sort === 'relevance'
              ? 'background: var(--color-primary); color: var(--color-primary-contrast)'
              : 'background: var(--color-surface)'"
            @click="sort = 'relevance'; runSearch()"
          >
            En alakalı
          </button>
          <button
            type="button"
            class="px-3 py-1.5"
            :style="sort === 'newest'
              ? 'background: var(--color-primary); color: var(--color-primary-contrast)'
              : 'background: var(--color-surface)'"
            @click="sort = 'newest'; runSearch()"
          >
            En yeni
          </button>
        </div>
      </div>

      <details class="text-sm">
        <summary class="cursor-pointer select-none" style="color: var(--color-text-muted)">
          Esas/Karar No ile doğrudan bul (atıftan gelen bir karara ulaşmak için)
        </summary>
        <div class="mt-2 flex flex-wrap gap-2">
          <input
            v-model="esasNo"
            type="text"
            placeholder="Esas No, örn. 2021/7042"
            class="rounded-lg border px-3 py-1.5"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
          <input
            v-model="kararNo"
            type="text"
            placeholder="Karar No"
            class="rounded-lg border px-3 py-1.5"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
          <button
            type="button"
            class="rounded-lg border px-3 py-1.5"
            style="border-color: var(--color-border); background: var(--color-surface)"
            @click="runSearch"
          >
            Bul
          </button>
        </div>
      </details>
      <SourceFreshness source-type="court_decision" />
    </form>

    <SearchProgressSteps v-if="loading" :active-stage="activeStage" class="mb-4" />
    <div v-if="!loading && searched && results.length === 0" class="py-10 text-center" style="color: var(--color-text-muted)">
      Sonuç bulunamadı. Farklı bir arama terimi deneyin veya AI Sohbet ile sorunuzu doğal dilde sorun.
    </div>
    <div v-else-if="!loading" class="space-y-3">
      <p v-if="searched" class="text-xs" style="color: var(--color-text-muted)">{{ count }} sonuç</p>
      <div
        v-if="deepSearchRan"
        class="rounded-lg border px-3 py-2 text-xs"
        style="border-color: var(--color-border); background: var(--color-bg); color: var(--color-text-muted)"
      >
        Sonuçlar canlı kaynak taramasıyla genişletildi ve alaka düzeyine göre yeniden sıralandı.
      </div>
      <div
        v-if="fallback"
        class="rounded-lg border px-3 py-2 text-xs"
        style="border-color: var(--color-border); background: var(--color-bg); color: var(--color-text-muted)"
      >
        Sorgunuzla birebir eşleşen sonuç yok — aşağıdakiler en yakın eşleşmelerdir, alaka düzeyine göre sıralanmıştır.
      </div>
      <DocumentCard v-for="doc in results" :key="doc.id" :doc="doc" />
    </div>
  </div>
</template>
