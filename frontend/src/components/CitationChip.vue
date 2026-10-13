<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import type { Citation } from '@/api/types'

// One source an answer drew on: collapsed to a title, expandable to the
// passages that were actually given to the model, each linking to the
// place in the document it came from.
const props = defineProps<{
  citation: Citation
  /** The passage label ("2.1") or source number ("2") a clicked marker points at, if it is in this source. */
  focus?: string | null
}>()

const expanded = ref(false)
const root = ref<HTMLElement | null>(null)

const hasPage = computed(() => props.citation.doc_type !== 'case_document')
const passages = computed(() => props.citation.passages ?? [])

// A marker in the answer was clicked: open this source and bring it into view.
watch(
  () => props.focus,
  (focus) => {
    if (!focus) return
    expanded.value = true
    root.value?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  },
)

function passageLink(start: number, end: number) {
  return { name: 'document-detail', params: { id: props.citation.document_id }, query: { p: `${start}-${end}` } }
}
</script>

<template>
  <div ref="root" class="rounded-lg border text-sm" style="border-color: var(--color-border); background: var(--color-bg)">
    <button
      type="button"
      class="flex w-full items-center gap-2 px-3 py-2 text-left"
      :aria-expanded="expanded"
      @click="expanded = !expanded"
    >
      <span
        class="flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-semibold"
        style="background: var(--color-primary); color: var(--color-primary-contrast)"
      >
        {{ citation.index }}
      </span>
      <span class="min-w-0 flex-1 truncate font-medium">{{ citation.title }}</span>
      <span class="shrink-0 text-xs" style="color: var(--color-text-muted)">{{ expanded ? '▲' : '▼' }}</span>
    </button>
    <div v-if="expanded" class="border-t px-3 py-2" style="border-color: var(--color-border)">
      <div class="mb-2 text-xs" style="color: var(--color-text-muted)">
        {{ citation.source }} <span v-if="citation.ref">· {{ citation.ref }}</span>
      </div>

      <template v-if="passages.length">
        <div
          v-for="passage in passages"
          :key="passage.label"
          class="mb-2 rounded border-l-2 pl-2"
          :style="
            focus === passage.label
              ? 'border-color: var(--color-primary); background: var(--color-surface)'
              : 'border-color: var(--color-border)'
          "
        >
          <div class="mb-0.5 flex items-center gap-2 text-xs" style="color: var(--color-text-muted)">
            <span class="font-semibold">{{ passage.label }}</span>
            <router-link v-if="hasPage" :to="passageLink(passage.start, passage.end)" style="color: var(--color-primary)">
              Belgede göster →
            </router-link>
          </div>
          <p class="whitespace-pre-line text-sm">{{ passage.text }}</p>
        </div>
      </template>
      <p v-else class="mb-2 whitespace-pre-line text-sm">{{ citation.snippet }}</p>

      <router-link
        v-if="hasPage"
        :to="{ name: 'document-detail', params: { id: citation.document_id } }"
        class="text-xs font-medium"
        style="color: var(--color-primary)"
      >
        Kaynağın tamamını görüntüle →
      </router-link>
    </div>
  </div>
</template>
