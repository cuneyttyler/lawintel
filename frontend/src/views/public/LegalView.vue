<script setup lang="ts">
import { computed } from 'vue'

import { LEGAL } from '@/content/legal'

const props = defineProps<{ doc: keyof typeof LEGAL }>()
const text = computed(() => LEGAL[props.doc])
</script>

<template>
  <article class="mx-auto max-w-3xl px-4 py-10 sm:px-6">
    <h1 class="text-2xl font-semibold">{{ text.title }}</h1>
    <p class="mb-4 mt-1 text-xs" style="color: var(--color-text-muted)">Son güncelleme: {{ text.updated }}</p>

    <p class="mb-6 rounded-lg border px-3 py-2 text-xs" style="border-color: #a15c00" role="note">
      ⚠️ Bu metin taslaktır: henüz bir hukukçu tarafından incelenmemiştir ve köşeli parantez içindeki bilgiler
      tamamlanmamıştır.
    </p>

    <section v-for="section in text.sections" :key="section.heading" class="mb-6">
      <h2 class="mb-2 text-base font-semibold">{{ section.heading }}</h2>
      <p v-for="(paragraph, i) in section.paragraphs" :key="i" class="mb-2 text-sm leading-relaxed">{{ paragraph }}</p>
    </section>
  </article>
</template>
