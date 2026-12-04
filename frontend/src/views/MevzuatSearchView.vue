<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { listNormTypes } from '@/api/documents'
import BrandMark from '@/components/BrandMark.vue'
import SearchResults from '@/components/SearchResults.vue'
import SourceFreshness from '@/components/SourceFreshness.vue'
import { useDocumentSearch } from '@/composables/useDocumentSearch'

// Mevzuat Arama, split out from karar search (product.md §14.3 feedback #6)
// — a different task (legislation vs case law), with its own filter that
// matters here and nowhere else: the norm hierarchy (§14.4).
const query = ref('')
const normType = ref('')
const sort = ref<'relevance' | 'newest'>('relevance')

const normTypes = ref<string[]>([])

const { outcome, loading, searched, stage, error, limitReached, cachedParams, search, goToPage, searchLive } = useDocumentSearch(() => ({
  q: query.value || undefined,
  doc_type: 'legislation',
  norm_type: normType.value || undefined,
  sort: sort.value,
}), 'legislation')

if (cachedParams) {
  query.value = cachedParams.q ?? ''
  normType.value = cachedParams.norm_type ?? ''
  sort.value = cachedParams.sort ?? 'relevance'
}

async function loadNormTypes() {
  try {
    normTypes.value = await listNormTypes()
  } catch {
    normTypes.value = []
  }
}

async function onPage(page: number) {
  await goToPage(page)
  window.scrollTo({ top: 0 })
}

onMounted(() => {
  loadNormTypes()
})
</script>

<template>
  <div
    class="mx-auto max-w-4xl px-4 py-8 sm:px-6"
    :class="{ 'flex min-h-[70vh] flex-col justify-center': !searched && !loading }"
  >
    <BrandMark class="mb-4 justify-center" />
    <h1 class="mb-1 text-center text-2xl font-semibold">Mevzuat Arama</h1>
    <p class="mb-6 text-sm" style="color: var(--color-text-muted)">
      Kanun, KHK, tüzük, yönetmelik ve tebliğler içinde arama yapın (mevzuat.gov.tr, Resmi Gazete). Mevzuat,
      içtihada göre çok daha yavaş değişen ve merkezi olarak yayımlanan bir kaynak olduğu için AI Sohbet'in
      burada verdiği yanıtlar genellikle daha istikrarlıdır — yine de her zaman kaynağı kontrol edin.
    </p>

    <form class="mb-6 space-y-3" @submit.prevent="search">
      <div class="flex gap-2">
        <input
          v-model="query"
          type="search"
          placeholder="Mevzuat içinde ara…"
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
          v-model="normType"
          class="rounded-lg border px-3 py-1.5"
          style="border-color: var(--color-border); background: var(--color-surface)"
          @change="search"
        >
          <option value="">Tüm normlar</option>
          <option v-for="n in normTypes" :key="n" :value="n">{{ n }}</option>
        </select>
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
      <SourceFreshness source-type="legislation" />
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
