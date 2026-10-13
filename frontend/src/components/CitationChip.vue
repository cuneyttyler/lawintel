<script setup lang="ts">
import { ref } from 'vue'

import type { Citation } from '@/api/types'

defineProps<{ citation: Citation }>()
const expanded = ref(false)
</script>

<template>
  <div class="rounded-lg border text-sm" style="border-color: var(--color-border); background: var(--color-bg)">
    <button
      class="flex w-full items-center gap-2 px-3 py-2 text-left"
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
      <div class="mb-1 text-xs" style="color: var(--color-text-muted)">
        {{ citation.source }} <span v-if="citation.ref">· {{ citation.ref }}</span>
      </div>
      <p class="mb-2 whitespace-pre-line text-sm">{{ citation.snippet }}</p>
      <router-link
        :to="{ name: 'document-detail', params: { id: citation.document_id } }"
        class="text-xs font-medium"
        style="color: var(--color-primary)"
      >
        Kaynağın tamamını görüntüle →
      </router-link>
    </div>
  </div>
</template>
