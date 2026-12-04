<script setup lang="ts">
import { computed } from 'vue'

import type { SearchOutcome, SearchStage } from '@/api/documents'
import DocumentCard from '@/components/DocumentCard.vue'
import SearchProgressSteps from '@/components/SearchProgressSteps.vue'

// Everything below the search form on Karar Arama and Mevzuat Arama:
// progress, the notices that say what kind of answer this is, the result
// cards, paging, and the "also search the live sources" action.
const props = defineProps<{
  outcome: SearchOutcome
  loading: boolean
  searched: boolean
  stage: SearchStage | null
  error: string
  /** The free allowance is used up: offer a subscription. */
  limitReached?: boolean
  /** False when there is no query text: there is nothing to ask the live sites for. */
  canSearchLive: boolean
}>()

const emit = defineEmits<{ page: [page: number]; live: [] }>()

const countLabel = computed(() => {
  const n = props.outcome.count.toLocaleString('tr-TR')
  return props.outcome.moreAvailable ? `${n}+ sonuç` : `${n} sonuç`
})

const notice = 'rounded-lg border px-3 py-2 text-xs'
const noticeStyle = 'border-color: var(--color-border); background: var(--color-bg); color: var(--color-text-muted)'
</script>

<template>
  <!-- The live step is the only slow one; a local search is over before a
       progress box would be worth reading, so it gets a plain line. -->
  <SearchProgressSteps v-if="loading && stage === 'live'" :active-stage="stage" class="mb-4" />
  <p v-else-if="loading" class="py-6 text-center text-sm" style="color: var(--color-text-muted)" role="status">
    Aranıyor…
  </p>

  <div
    v-else-if="error && limitReached"
    class="mx-auto my-8 max-w-xl rounded-xl border px-5 py-6 text-center"
    style="border-color: var(--color-primary); background: var(--color-surface)"
    role="alert"
    data-testid="search-limit"
  >
    <p class="mb-3 text-sm font-medium">{{ error }}</p>
    <router-link
      to="/fiyatlar"
      class="inline-block rounded-lg px-5 py-2 text-sm font-semibold"
      style="background: var(--color-primary); color: var(--color-primary-contrast)"
    >
      Abone ol
    </router-link>
  </div>
  <p v-else-if="error" class="py-10 text-center text-sm" style="color: var(--color-danger)" role="alert">
    {{ error }}
  </p>

  <div v-else-if="searched && outcome.results.length === 0" class="py-10 text-center" style="color: var(--color-text-muted)">
    <p>Sonuç bulunamadı. Farklı bir arama terimi deneyin veya AI Sohbet ile sorunuzu doğal dilde sorun.</p>
    <p v-if="outcome.liveSearch" class="mt-2 text-xs">Veritabanımızda ve canlı kaynaklarda arandı.</p>
    <button
      v-else-if="canSearchLive"
      type="button"
      class="mt-4 rounded-lg border px-3 py-1.5 text-sm"
      style="border-color: var(--color-border); background: var(--color-surface); color: var(--color-text)"
      @click="emit('live')"
    >
      Canlı kaynaklarda da ara
    </button>
  </div>

  <div v-else-if="searched" class="space-y-3">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <p class="text-xs" style="color: var(--color-text-muted)">{{ countLabel }}</p>
      <button
        v-if="canSearchLive && !outcome.liveSearch"
        type="button"
        class="text-xs underline"
        style="color: var(--color-primary)"
        title="Mahkemelerin kendi sitelerinde bu sorguyu şimdi arar; en son yayımlanan kararları yakalar ve birkaç saniye sürer."
        @click="emit('live')"
      >
        Canlı kaynaklarda da ara
      </button>
    </div>

    <div v-if="outcome.liveSearch" :class="notice" :style="noticeStyle" data-testid="live-notice">
      <template v-if="outcome.liveAdded > 0">
        Bu arama için mahkemelerin kendi siteleri de tarandı; sorgunuzla eşleşen {{ outcome.liveAdded }} yeni belge
        bulundu ve alaka sırasına göre sonuçlara eklendi.
      </template>
      <template v-else>
        Bu arama için mahkemelerin kendi siteleri de tarandı; sorgunuzla eşleşen yeni bir belge bulunmadı.
      </template>
    </div>
    <div v-if="outcome.fallback" :class="notice" :style="noticeStyle">
      Sorgunuzdaki tüm kelimeleri içeren bir belge yok — aşağıdakiler en yakın eşleşmelerdir.
    </div>
    <div v-if="outcome.moreAvailable" :class="notice" :style="noticeStyle">
      Daha fazla eşleşme var; en alakalı {{ outcome.count.toLocaleString('tr-TR') }} tanesi gösteriliyor. Daraltmak için
      filtreleri kullanın veya sorgunuza kelime ekleyin.
    </div>

    <DocumentCard v-for="doc in outcome.results" :key="doc.id" :doc="doc" />

    <nav v-if="outcome.numPages > 1" class="flex items-center justify-center gap-3 pt-2 text-sm" aria-label="Sayfalar">
      <button
        type="button"
        class="rounded-lg border px-3 py-1.5 disabled:opacity-40"
        style="border-color: var(--color-border); background: var(--color-surface)"
        :disabled="outcome.page <= 1"
        @click="emit('page', outcome.page - 1)"
      >
        ← Önceki
      </button>
      <span style="color: var(--color-text-muted)">Sayfa {{ outcome.page }} / {{ outcome.numPages }}</span>
      <button
        type="button"
        class="rounded-lg border px-3 py-1.5 disabled:opacity-40"
        style="border-color: var(--color-border); background: var(--color-surface)"
        :disabled="outcome.page >= outcome.numPages"
        @click="emit('page', outcome.page + 1)"
      >
        Sonraki →
      </button>
    </nav>
  </div>
</template>
