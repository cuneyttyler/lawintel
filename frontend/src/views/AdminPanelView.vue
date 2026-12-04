<script setup lang="ts">
const tabs = [
  { name: 'admin-crawler', to: '/admin/crawler', label: 'Crawler' },
  { name: 'admin-llm', to: '/admin/llm', label: 'LLM Ayarları' },
  { name: 'admin-usage', to: '/admin/usage', label: 'Kullanım' },
]
</script>

<template>
  <div class="mx-auto max-w-4xl px-4 py-8 sm:px-6">
    <h1 class="mb-1 text-2xl font-semibold">Admin Paneli</h1>
    <p class="mb-6 text-sm" style="color: var(--color-text-muted)">
      Yalnızca yöneticiler bu sayfayı görebilir.
    </p>

    <div class="mb-6 flex gap-1 border-b" style="border-color: var(--color-border)">
      <router-link
        v-for="tab in tabs"
        :key="tab.name"
        :to="tab.to"
        class="border-b-2 px-4 py-2 text-sm font-medium"
        :style="
          $route.name === tab.name
            ? 'border-color: var(--color-primary); color: var(--color-primary)'
            : 'border-color: transparent; color: var(--color-text-muted)'
        "
      >
        {{ tab.label }}
      </router-link>
    </div>

    <router-view />
  </div>
</template>
