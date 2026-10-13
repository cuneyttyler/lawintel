<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { listNormTypes, streamSearch, type SearchStage } from '@/api/documents'
import type { DocumentListItem } from '@/api/types'
import DocumentCard from '@/components/DocumentCard.vue'
import SearchProgressSteps from '@/components/SearchProgressSteps.vue'
import SourceFreshness from '@/components/SourceFreshness.vue'

// Mevzuat Arama, split out from karar search (product.md §14.3 feedback #6)
// — a different task (legislation vs case law), with its own filter that
// matters here and nowhere else: the norm hierarchy (§14.4).
const query = ref('')
const normType = ref('')
const sort = ref<'relevance' | 'newest'>('relevance')

const normTypes = ref<string[]>([])
const results = ref<DocumentListItem[]>([])
const count = ref(0)
const loading = ref(false)
const searched = ref(false)
const fallback = ref(false)
const deepSearchRan = ref(false)
const activeStage = ref<SearchStage | null>(null)

async function loadNormTypes() {
  try {
    normTypes.value = await listNormTypes()
  } catch {
    normTypes.value = []
  }
}

async function runSearch() {
  loading.value = true
  searched.value = true
  activeStage.value = null
  await streamSearch(
    {
      q: query.value || undefined,
      doc_type: 'legislation',
      norm_type: normType.value || undefined,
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

onMounted(() => {
  loadNormTypes()
  runSearch()
})
</script>

<template>
  <div class="mx-auto max-w-4xl px-6 py-8">
    <h1 class="mb-1 text-2xl font-semibold">Mevzuat Arama</h1>
    <p class="mb-6 text-sm" style="color: var(--color-text-muted)">
      Kanun, KHK, tüzük, yönetmelik ve tebliğler içinde arama yapın (mevzuat.gov.tr, Resmi Gazete). Mevzuat,
      içtihada göre çok daha yavaş değişen ve merkezi olarak yayımlanan bir kaynak olduğu için AI Sohbet'in
      burada verdiği yanıtlar genellikle daha istikrarlıdır — yine de her zaman kaynağı kontrol edin.
    </p>

    <form class="mb-6 space-y-3" @submit.prevent="runSearch">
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
          @change="runSearch"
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
      <SourceFreshness source-type="legislation" />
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
