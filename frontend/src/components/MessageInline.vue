<script setup lang="ts">
import type { Citation } from '@/api/types'

import type { Inline } from './markdown'

// One run of inline content inside an answer: styled text, and citation
// markers as buttons that open the source they point at. A marker that
// points at nothing the answer was given is shown struck through instead:
// it is exactly the kind of reference the reader must not trust.
const props = defineProps<{ inlines: Inline[]; citations: Citation[] }>()
const emit = defineEmits<{ cite: [label: string] }>()

function describe(label: string): { known: boolean; title: string } {
  const [sourceNo, passageNo] = label.split('.').map(Number)
  const source = props.citations.find((c) => c.index === sourceNo)
  if (!source) return { known: false, title: 'Bu atıf verilen kaynaklardan birine karşılık gelmiyor.' }
  if (passageNo !== undefined && source.passages && passageNo > source.passages.length) {
    return { known: false, title: 'Bu atıf kaynağın verilen bölümlerinden birine karşılık gelmiyor.' }
  }
  return { known: true, title: source.title }
}
</script>

<template>
  <template v-for="(part, i) in inlines" :key="i">
    <template v-if="part.kind === 'text'">
      <code
        v-if="part.code"
        class="rounded px-1 text-[0.9em]"
        style="background: var(--color-bg)"
      >{{ part.text }}</code>
      <strong v-else-if="part.bold" :class="{ italic: part.italic }">{{ part.text }}</strong>
      <em v-else-if="part.italic">{{ part.text }}</em>
      <template v-else>{{ part.text }}</template>
    </template>
    <button
      v-else-if="describe(part.label).known"
      type="button"
      class="mx-0.5 rounded px-1 align-baseline text-xs font-semibold"
      style="background: var(--color-bg); color: var(--color-primary); border: 1px solid var(--color-border)"
      :title="describe(part.label).title"
      :aria-label="`Kaynak ${part.label}: ${describe(part.label).title}`"
      @click="emit('cite', part.label)"
    >
      {{ part.label }}
    </button>
    <span
      v-else
      class="mx-0.5 rounded px-1 text-xs font-semibold line-through"
      style="background: var(--color-bg); color: var(--color-danger); border: 1px solid var(--color-danger)"
      :title="describe(part.label).title"
    >
      {{ part.label }}
    </span>
  </template>
</template>
