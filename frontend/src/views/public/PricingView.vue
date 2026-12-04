<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { fetchPlans } from '@/api/auth'
import type { PlanCatalogue } from '@/api/types'

const catalogue = ref<PlanCatalogue | null>(null)
const failed = ref(false)

const NAMES: Record<string, string> = { free: 'Ücretsiz', pro: 'Pro' }
const NOTES: Record<string, string> = {
  free: 'Günlük sınırlı arama ve yapay zekâ sohbet hakkı.',
  pro: 'Sınırsız arama, yapay zekâ özeti ve tüm avukatlık araçları.',
}
const PRICES: Record<string, { amount: string; unit: string }> = {
  free: { amount: '0 TL', unit: '/ ay' },
  pro: { amount: '1.000 TL', unit: '/ ay' },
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
      Ücretsiz planda günlük karar/mevzuat araması ve AI Sohbet hakkı sunulur. Pro plan ile sınırsız arama,
      yapay zekâ özeti ve tüm dosya/dilekçe araçlarına erişebilirsiniz.
    </p>

    <p v-if="failed" class="text-sm" style="color: var(--color-danger)" role="alert">Planlar yüklenemedi.</p>

    <div v-if="catalogue" class="grid gap-6 md:grid-cols-2">
      <section
        v-for="plan in catalogue.plans" :key="plan.key" class="flex flex-col rounded-xl border p-6"
        style="border-color: var(--color-border); background: var(--color-surface)" :data-testid="`plan-${plan.key}`"
      >
        <div class="flex items-baseline justify-between gap-2">
          <h2 class="text-lg font-semibold">{{ NAMES[plan.key] ?? plan.key }}</h2>
          <div v-if="PRICES[plan.key]" class="text-right">
            <span class="text-2xl font-bold" style="color: var(--color-primary)">{{ PRICES[plan.key].amount }}</span>
            <span class="text-xs" style="color: var(--color-text-muted)"> {{ PRICES[plan.key].unit }}</span>
          </div>
        </div>
        <p class="mb-4 mt-1 text-xs" style="color: var(--color-text-muted)">{{ NOTES[plan.key] }}</p>
        <dl class="flex-1 space-y-2 text-sm">
          <div v-for="kind in catalogue.kinds" :key="kind.kind" class="flex justify-between gap-3">
            <dt style="color: var(--color-text-muted)">{{ kind.label }}</dt>
            <dd class="shrink-0 font-medium">
              {{
                plan.limits[kind.kind] === null
                  ? 'Sınırsız'
                  : plan.limits[kind.kind] === 0
                    ? 'Abonelere özel'
                    : `${plan.limits[kind.kind]} / ${kind.period === 'daily' ? 'gün' : 'ay'}`
              }}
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
        <router-link
          v-else to="/register"
          class="mt-5 block rounded-lg px-4 py-2 text-center text-sm font-medium"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
        >
          Pro’ya geç (1.000 TL / ay)
        </router-link>
      </section>
    </div>
  </div>
</template>
