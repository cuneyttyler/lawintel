<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'

import { listChambers } from '@/api/documents'
import { listSources } from '@/api/jurisdictions'
import type { Source } from '@/api/types'
import BrandMark from '@/components/BrandMark.vue'
import SearchResults from '@/components/SearchResults.vue'
import SourceFreshness from '@/components/SourceFreshness.vue'
import { useDocumentSearch } from '@/composables/useDocumentSearch'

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

const { outcome, loading, searched, stage, error, limitReached, cachedParams, search, goToPage, searchLive } = useDocumentSearch(() => ({
  q: query.value || undefined,
  doc_type: 'decision',
  source: sourceKey.value || undefined,
  chamber: chamber.value || undefined,
  date_from: dateFrom.value || undefined,
  date_to: dateTo.value || undefined,
  esas_no: esasNo.value || undefined,
  karar_no: kararNo.value || undefined,
  sort: sort.value,
}), 'decision')

if (cachedParams) {
  query.value = cachedParams.q ?? ''
  sourceKey.value = cachedParams.source ?? ''
  chamber.value = cachedParams.chamber ?? ''
  dateFrom.value = cachedParams.date_from ?? ''
  dateTo.value = cachedParams.date_to ?? ''
  esasNo.value = cachedParams.esas_no ?? ''
  kararNo.value = cachedParams.karar_no ?? ''
  sort.value = cachedParams.sort ?? 'relevance'
}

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

async function onPage(page: number) {
  await goToPage(page)
  window.scrollTo({ top: 0 })
}

// A chamber belongs to one court: changing the court clears it.
watch(sourceKey, () => {
  chamber.value = ''
  loadChambers()
})

onMounted(() => {
  loadSources()
  loadChambers()
})
</script>

<template>
  <div
    class="mx-auto max-w-4xl px-4 py-8 sm:px-6"
    :class="{ 'flex min-h-[70vh] flex-col justify-center': !searched && !loading }"
  >
    <BrandMark class="mb-4 justify-center" />
    <h1 class="mb-1 text-center text-2xl font-semibold">Karar Arama</h1>
    <p class="mb-6 text-sm" style="color: var(--color-text-muted)">
      Yargıtay, Danıştay, bölge adliye mahkemeleri ve Anayasa Mahkemesi kararları içinde arama yapın. Uyuşmazlığı
      kendi cümlelerinizle de yazabilirsiniz.
    </p>

    <form class="mb-6 space-y-3" @submit.prevent="search">
      <div class="flex gap-2">
        <input
          v-model="query"
          type="search"
          placeholder="Karar içinde ara…"
          aria-label="Karar içinde ara"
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
          @change="search"
        >
          <option value="">Tüm mahkemeler</option>
          <option v-for="s in sources" :key="s.key" :value="s.key">{{ s.name }}</option>
        </select>
        <select
          v-model="chamber"
          class="rounded-lg border px-3 py-1.5"
          style="border-color: var(--color-border); background: var(--color-surface)"
          @change="search"
        >
          <option value="">Tüm daireler</option>
          <option v-for="c in chambers" :key="c" :value="c">{{ c }}</option>
        </select>
        <input
          v-model="dateFrom"
          type="date"
          class="rounded-lg border px-3 py-1.5"
          style="border-color: var(--color-border); background: var(--color-surface)"
          @change="search"
        />
        <span style="color: var(--color-text-muted)">–</span>
        <input
          v-model="dateTo"
          type="date"
          class="rounded-lg border px-3 py-1.5"
          style="border-color: var(--color-border); background: var(--color-surface)"
          @change="search"
        />
        <div class="ml-auto flex overflow-hidden rounded-lg border" style="border-color: var(--color-border)">
          <button
            type="button"
            class="px-3 py-1.5"
            :style="sort === 'relevance'
              ? 'background: var(--color-primary); color: var(--color-primary-contrast)'
              : 'background: var(--color-surface)'"
            @click="sort = 'relevance'; search()"
          >
            En alakalı
          </button>
          <button
            type="button"
            class="px-3 py-1.5"
            :style="sort === 'newest'
              ? 'background: var(--color-primary); color: var(--color-primary-contrast)'
              : 'background: var(--color-surface)'"
            @click="sort = 'newest'; search()"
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
            @click="search"
          >
            Bul
          </button>
        </div>
      </details>
      <SourceFreshness source-type="court_decision" />
    </form>

    <SearchResults
      :outcome="outcome"
      :loading="loading"
      :searched="searched"
      :stage="stage"
      :error="error"
      :limit-reached="limitReached"
      :can-search-live="!!query"
      @page="onPage"
      @live="searchLive"
    />
  </div>
</template>
