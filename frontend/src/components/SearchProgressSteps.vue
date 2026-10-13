<script setup lang="ts">
import { computed } from 'vue'

// Plain-language labels on purpose — lawyers using this don't need to know
// "embedding" is involved, just what's actually happening.
const STEPS = [
  { key: 'db', label: 'Veritabanımızda aranıyor' },
  { key: 'live', label: "Yargıtay, Danıştay, AYM ve mevzuat.gov.tr'de canlı aranıyor" },
  { key: 'rerank', label: 'Sonuçlar alaka düzeyine göre sıralanıyor' },
] as const

const props = defineProps<{
  /** Current stage reported by the backend, or null when idle/done. */
  activeStage: 'db' | 'live' | 'rerank' | null
}>()

const activeIndex = computed(() => STEPS.findIndex((s) => s.key === props.activeStage))

function stepState(index: number): 'pending' | 'active' | 'done' {
  if (activeIndex.value === -1) return 'pending'
  if (index < activeIndex.value) return 'done'
  if (index === activeIndex.value) return 'active'
  return 'pending'
}
</script>

<template>
  <div
    class="flex flex-col gap-2 rounded-lg border px-4 py-3 text-sm"
    style="border-color: var(--color-border); background: var(--color-surface)"
  >
    <div v-for="(step, i) in STEPS" :key="step.key" class="flex items-center gap-2.5">
      <span
        v-if="stepState(i) === 'done'"
        class="flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] leading-none"
        style="background: var(--color-primary); color: var(--color-primary-contrast)"
      >
        ✓
      </span>
      <span
        v-else-if="stepState(i) === 'active'"
        class="h-4 w-4 shrink-0 animate-spin rounded-full border-2"
        style="border-color: var(--color-border); border-top-color: var(--color-primary)"
      />
      <span
        v-else
        class="h-4 w-4 shrink-0 rounded-full border-2"
        style="border-color: var(--color-border)"
      />
      <span :style="stepState(i) === 'pending' ? 'color: var(--color-text-muted)' : ''">
        {{ step.label }}
      </span>
    </div>
  </div>
</template>
