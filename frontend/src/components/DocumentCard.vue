<script setup lang="ts">
import type { DocumentListItem } from '@/api/types'

defineProps<{ doc: DocumentListItem }>()

const typeLabel: Record<string, string> = { decision: 'Karar', legislation: 'Mevzuat' }
</script>

<template>
  <router-link
    :to="{ name: 'document-detail', params: { id: doc.id } }"
    class="block rounded-xl border p-4 transition-shadow hover:shadow-sm"
    style="border-color: var(--color-border); background: var(--color-surface)"
  >
    <div class="mb-1.5 flex flex-wrap items-center gap-2 text-xs">
      <span
        class="rounded-full px-2 py-0.5 font-medium"
        style="background: var(--color-accent); color: white"
      >
        {{ typeLabel[doc.doc_type] ?? doc.doc_type }}
      </span>
      <span style="color: var(--color-text-muted)">{{ doc.source_name }}</span>
      <span v-if="doc.norm_type" style="color: var(--color-text-muted)">· {{ doc.norm_type }}</span>
      <span v-if="doc.court_chamber" style="color: var(--color-text-muted)">· {{ doc.court_chamber }}</span>
      <span v-if="doc.decision_date" style="color: var(--color-text-muted)">· {{ doc.decision_date }}</span>
      <span v-if="doc.esas_no" style="color: var(--color-text-muted)">· E.{{ doc.esas_no }}</span>
      <span v-if="doc.karar_no" style="color: var(--color-text-muted)">K.{{ doc.karar_no }}</span>
      <span
        v-if="doc.duplicate_count > 1"
        class="rounded-full px-2 py-0.5 font-medium"
        style="background: var(--color-bg); color: var(--color-text-muted); border: 1px solid var(--color-border)"
        :title="`Aynı içerikte ${doc.duplicate_count} karar bulundu — muhtemelen seri dava`"
      >
        +{{ doc.duplicate_count - 1 }} benzer karar
      </span>
    </div>
    <h3 class="mb-1 font-medium">{{ doc.title }}</h3>
    <p class="text-sm" style="color: var(--color-text-muted)">{{ doc.snippet }}</p>
  </router-link>
</template>
