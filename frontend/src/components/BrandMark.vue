<script setup lang="ts">
// The LawIntel mark: scales of justice, with the name beside it.
defineProps<{ size?: number }>()
</script>

<template>
  <span class="inline-flex items-center gap-2.5" data-testid="brand-mark">
    <svg
      :width="size ?? 40" :height="size ?? 40" viewBox="0 0 48 48" fill="none" aria-hidden="true"
      style="color: var(--color-primary)"
    >
      <rect width="48" height="48" rx="12" fill="currentColor" opacity="0.12" />
      <g stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">
        <path d="M24 9v28M16 38h16M10 15h28" />
        <path d="M10 15l-5 11a6 6 0 0 0 10 0zM38 15l-5 11a6 6 0 0 0 10 0z" />
      </g>
    </svg>
    <span class="text-3xl font-bold tracking-tight" style="color: var(--color-primary)">LawIntel</span>
  </span>
</template>
