<script setup lang="ts">
import { computed } from 'vue'

import type { Citation } from '@/api/types'

import MessageInline from './MessageInline.vue'
import { parseMarkdown } from './markdown'

// An assistant answer: its Markdown rendered as headings, lists and
// emphasis, and its citation markers as buttons (see markdown.ts and
// MessageInline.vue). Re-parsed as the answer streams in; a construct that
// is still half-written simply shows as text until its closing characters
// arrive.
const props = defineProps<{ content: string; citations: Citation[] }>()
const emit = defineEmits<{ cite: [label: string] }>()

const blocks = computed(() => parseMarkdown(props.content))

// Answers sit inside a chat bubble, so headings are scaled down: a model's
// "#" is a section title within a reply, not a page title.
const HEADING_CLASS = ['text-base font-semibold', 'text-base font-semibold', 'text-sm font-semibold']
</script>

<template>
  <div class="space-y-2">
    <template v-for="(block, i) in blocks" :key="i">
      <component
        :is="`h${Math.min(block.level + 2, 6)}`"
        v-if="block.kind === 'heading'"
        :class="HEADING_CLASS[Math.min(block.level, 3) - 1]"
      >
        <MessageInline :inlines="block.inlines" :citations="citations" @cite="emit('cite', $event)" />
      </component>

      <component
        :is="block.ordered ? 'ol' : 'ul'"
        v-else-if="block.kind === 'list'"
        class="space-y-1 pl-5"
        :class="block.ordered ? 'list-decimal' : 'list-disc'"
      >
        <li v-for="(item, j) in block.items" :key="j" :style="item.depth ? `margin-left: ${item.depth * 1.25}rem` : ''">
          <MessageInline :inlines="item.inlines" :citations="citations" @cite="emit('cite', $event)" />
        </li>
      </component>

      <hr v-else-if="block.kind === 'rule'" style="border-color: var(--color-border)" />

      <p v-else class="whitespace-pre-line">
        <MessageInline :inlines="block.inlines" :citations="citations" @cite="emit('cite', $event)" />
      </p>
    </template>
  </div>
</template>
