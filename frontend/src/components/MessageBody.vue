<script setup lang="ts">
import { computed } from 'vue'

import type { Citation } from '@/api/types'

// An assistant answer, with its citation markers ([2] or [2.1]) turned into
// buttons that open the source they point at. A marker that points at
// nothing the answer was given is shown struck through instead: it is
// exactly the kind of reference the reader must not trust.
const props = defineProps<{ content: string; citations: Citation[] }>()
const emit = defineEmits<{ cite: [label: string] }>()

const MARKER = /\[(\d{1,2})(?:\.(\d{1,2}))?\]/g

type Segment = { kind: 'text'; text: string } | { kind: 'marker'; label: string; known: boolean; title: string }

function describe(label: string): { known: boolean; title: string } {
  const [sourceNo, passageNo] = label.split('.').map(Number)
  const source = props.citations.find((c) => c.index === sourceNo)
  if (!source) return { known: false, title: 'Bu atıf verilen kaynaklardan birine karşılık gelmiyor.' }
  if (passageNo !== undefined && source.passages && passageNo > source.passages.length) {
    return { known: false, title: 'Bu atıf kaynağın verilen bölümlerinden birine karşılık gelmiyor.' }
  }
  return { known: true, title: source.title }
}

const segments = computed<Segment[]>(() => {
  const out: Segment[] = []
  let cursor = 0
  for (const match of props.content.matchAll(MARKER)) {
    const index = match.index ?? 0
    if (index > cursor) out.push({ kind: 'text', text: props.content.slice(cursor, index) })
    const label = match[2] ? `${match[1]}.${match[2]}` : match[1]
    out.push({ kind: 'marker', label, ...describe(label) })
    cursor = index + match[0].length
  }
  if (cursor < props.content.length) out.push({ kind: 'text', text: props.content.slice(cursor) })
  return out
})
</script>

<template>
  <span class="whitespace-pre-line">
    <template v-for="(segment, i) in segments" :key="i">
      <template v-if="segment.kind === 'text'">{{ segment.text }}</template>
      <button
        v-else-if="segment.known"
        type="button"
        class="mx-0.5 rounded px-1 align-baseline text-xs font-semibold"
        style="background: var(--color-bg); color: var(--color-primary); border: 1px solid var(--color-border)"
        :title="segment.title"
        :aria-label="`Kaynak ${segment.label}: ${segment.title}`"
        @click="emit('cite', segment.label)"
      >
        {{ segment.label }}
      </button>
      <span
        v-else
        class="mx-0.5 rounded px-1 text-xs font-semibold line-through"
        style="background: var(--color-bg); color: var(--color-danger); border: 1px solid var(--color-danger)"
        :title="segment.title"
      >
        {{ segment.label }}
      </span>
    </template>
  </span>
</template>
