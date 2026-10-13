<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { listSources } from '@/api/jurisdictions'
import type { Source } from '@/api/types'

// When each source was last brought up to date (product.md §6: staleness
// must be visible, because research accuracy depends on it). A source that
// has never completed a crawl says so rather than showing nothing.
const props = defineProps<{ sourceType: 'court_decision' | 'legislation' }>()

const sources = ref<Source[]>([])

onMounted(async () => {
  try {
    sources.value = (await listSources()).filter((s) => s.source_type === props.sourceType)
  } catch {
    sources.value = []
  }
})

function when(value: string | null) {
  return value ? new Date(value).toLocaleDateString('tr-TR') : 'henüz güncellenmedi'
}
</script>

<template>
  <p v-if="sources.length" class="text-xs" style="color: var(--color-text-muted)">
    Son güncelleme:
    <span v-for="(s, i) in sources" :key="s.key">
      {{ s.name }} {{ when(s.last_synced_at) }}<template v-if="i < sources.length - 1"> · </template>
    </span>
  </p>
</template>
