<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { fetchPlans } from '@/api/auth'
import type { PlanCatalogue } from '@/api/types'

const catalogue = ref<PlanCatalogue | null>(null)
const failed = ref(false)

const NAMES: Record<string, string> = { free: 'Ücretsiz', pro: 'Pro', enterprise: 'Kurumsal' }
const NOTES: Record<string, string> = {
  free: 'Aramanın tamamı ve yapay zekâ özelliklerinin sınırlı bir kısmı.',
  pro: 'Tek başına çalışan avukatlar ve küçük bürolar için.',
  enterprise: 'Hukuk büroları ve hukuk departmanları için.',
}

onMounted(async () => {
  try {
    catalogue.value = await fetchPlans()
  } catch {
    failed.value = true
  }
})
</script>

<template>
  <div class="mx-auto max-w-5xl px-4 py-10 sm:px-6">
    <h1 class="mb-2 text-2xl font-semibold">Planlar</h1>
    <p class="mb-6 max-w-2xl text-sm" style="color: var(--color-text-muted)">
      Karar ve mevzuat araması, kütüphane, dosya ve görev takibi ile hesaplama araçları her planda sınırsızdır.
      Planlar, aylık yapay zekâ kullanımı ve belge yükleme hakkıyla ayrılır. Haklar her ayın ilk günü yenilenir.
    </p>

    <p v-if="failed" class="text-sm" style="color: var(--color-danger)" role="alert">Planlar yüklenemedi.</p>

    <div v-if="catalogue" class="grid gap-4 md:grid-cols-3">
      <section
        v-for="plan in catalogue.plans" :key="plan.key" class="rounded-xl border p-5"
        style="border-color: var(--color-border); background: var(--color-surface)" :data-testid="`plan-${plan.key}`"
      >
        <h2 class="text-lg font-semibold">{{ NAMES[plan.key] ?? plan.key }}</h2>
        <p class="mb-4 mt-1 text-xs" style="color: var(--color-text-muted)">{{ NOTES[plan.key] }}</p>
        <dl class="space-y-2 text-sm">
          <div v-for="kind in catalogue.kinds" :key="kind.kind" class="flex justify-between gap-3">
            <dt style="color: var(--color-text-muted)">{{ kind.label }}</dt>
            <dd class="shrink-0 font-medium">
              {{ plan.limits[kind.kind] === null ? 'Sınırsız' : `${plan.limits[kind.kind]} / ay` }}
            </dd>
          </div>
        </dl>
        <router-link
          v-if="plan.key === 'free'" to="/register"
          class="mt-5 block rounded-lg px-4 py-2 text-center text-sm font-medium"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
        >
          Ücretsiz başla
        </router-link>
        <p v-else class="mt-5 text-xs" style="color: var(--color-text-muted)">
          Ücretli planların fiyatı ve satın alma henüz açılmadı.
        </p>
      </section>
    </div>
  </div>
</template>
