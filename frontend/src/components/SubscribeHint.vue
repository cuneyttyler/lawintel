<script setup lang="ts">
// The "?" beside a paid feature's disabled button. Hovering (or focusing)
// it says the feature is for subscribers and links to the plans.
defineProps<{ small?: boolean }>()
</script>

<template>
  <span class="group relative ml-2 inline-flex align-middle">
    <router-link
      to="/fiyatlar"
      class="inline-flex items-center justify-center rounded-full border font-semibold"
      :class="small ? 'h-4 w-4 text-[10px]' : 'h-5 w-5 text-xs'"
      style="border-color: var(--color-border); color: var(--color-text-muted)"
      aria-label="Bu özellik için abone olun"
      data-testid="subscribe-hint"
    >
      ?
    </router-link>
    <span
      role="tooltip"
      class="pointer-events-none absolute bottom-full left-1/2 z-20 mb-2 hidden w-max max-w-[14rem] -translate-x-1/2 rounded-md px-2.5 py-1.5 text-center text-xs font-medium shadow group-hover:block group-focus-within:block"
      style="background: var(--color-primary); color: var(--color-primary-contrast)"
    >
      Bu özelliği kullanmak için abone olun
    </span>
  </span>
</template>
