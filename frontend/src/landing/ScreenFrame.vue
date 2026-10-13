<script setup lang="ts">
// A product screenshot in a plain browser-window frame. The frame gives a
// light-coloured screenshot an edge on a light page and keeps it from
// glaring on a dark one.
defineProps<{ src: string; alt: string; eager?: boolean }>()
</script>

<template>
  <figure class="overflow-hidden rounded-xl border shadow-xl shadow-black/5" style="border-color: var(--color-border); background: #fff">
    <div
      class="flex items-center gap-1.5 border-b px-3 py-2"
      style="border-color: var(--color-border); background: var(--color-bg)" aria-hidden="true"
    >
      <span v-for="n in 3" :key="n" class="h-2.5 w-2.5 rounded-full" style="background: var(--color-border)" />
    </div>
    <img :src="src" :alt="alt" :loading="eager ? 'eager' : 'lazy'" decoding="async" class="block h-auto w-full" />
  </figure>
</template>
