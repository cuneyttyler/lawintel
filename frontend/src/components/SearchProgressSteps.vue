<script setup lang="ts">
import { computed } from 'vue'

// Plain-language labels on purpose — lawyers using this don't need to know
// how the search works, just what is happening right now.
const STEPS = [
  { key: 'db', label: 'Veritabanımızda aranıyor' },
  { key: 'live', label: "Yargıtay, Danıştay, bölge mahkemeleri, AYM ve mevzuat.gov.tr'de canlı aranıyor" },
] as const

const props = defineProps<{
  /** Current stage reported by the backend, or null before the first one. */
  activeStage: 'db' | 'live' | null
}>()

const activeIndex = computed(() => STEPS.findIndex((s) => s.key === props.activeStage))

// Only the stages that are actually happening are listed. Most searches are
// answered from our own index and never reach the live step, so showing it
// as "pending" would promise something that is not going to occur.
const visibleSteps = computed(() => STEPS.slice(0, Math.max(activeIndex.value, 0) + 1))

function stepState(index: number): 'active' | 'done' {
  return index < activeIndex.value ? 'done' : 'active'
}
</script>

<template>
  <div
    class="flex flex-col gap-2 rounded-lg border px-4 py-3 text-sm"
    style="border-color: var(--color-border); background: var(--color-surface)"
    role="status"
  >
    <div v-for="(step, i) in visibleSteps" :key="step.key" class="flex items-center gap-2.5">
      <span
        v-if="stepState(i) === 'done'"
        class="flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] leading-none"
        style="background: var(--color-primary); color: var(--color-primary-contrast)"
      >
        ✓
      </span>
      <span
        v-else
        class="h-4 w-4 shrink-0 animate-spin rounded-full border-2"
        style="border-color: var(--color-border); border-top-color: var(--color-primary)"
      />
      <span>{{ step.label }}</span>
    </div>
  </div>
</template>
