<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import * as practiceApi from '@/api/practice'
import type { Matter, MatterStage } from '@/api/types'

const matters = ref<Matter[]>([])
const loading = ref(true)
const showNewForm = ref(false)
const newTitle = ref('')
const newClient = ref('')
const creating = ref(false)

const STAGES: { key: MatterStage; label: string }[] = [
  { key: 'on_inceleme', label: 'Ön İnceleme' },
  { key: 'dilekce_hazirligi', label: 'Dilekçe Hazırlığı' },
  { key: 'durusma_bekleniyor', label: 'Duruşma Bekleniyor' },
  { key: 'karar', label: 'Karar' },
  { key: 'kapanis', label: 'Kapanış' },
]

async function load() {
  loading.value = true
  try {
    matters.value = await practiceApi.listMatters()
  } finally {
    loading.value = false
  }
}

function mattersInStage(stage: MatterStage) {
  return matters.value.filter((m) => m.stage === stage)
}

async function moveStage(matter: Matter, stage: MatterStage) {
  const updated = await practiceApi.updateMatterStage(matter.id, stage)
  const idx = matters.value.findIndex((m) => m.id === matter.id)
  if (idx !== -1) matters.value[idx] = updated
}

async function createMatter() {
  if (!newTitle.value.trim() || creating.value) return
  creating.value = true
  try {
    const matter = await practiceApi.createMatter({ title: newTitle.value.trim(), client_name: newClient.value.trim() })
    matters.value.unshift(matter)
    newTitle.value = ''
    newClient.value = ''
    showNewForm.value = false
  } finally {
    creating.value = false
  }
}

const hasUyapMatters = computed(() => matters.value.some((m) => m.case_file))

onMounted(load)
</script>

<template>
  <div class="mx-auto max-w-7xl px-4 py-8 sm:px-6">
    <div class="mb-6 flex items-center justify-between">
      <div>
        <h1 class="text-2xl font-semibold">Dosyalarım</h1>
        <p class="text-sm" style="color: var(--color-text-muted)">
          Her dosya bir çalışma alanıdır: bağlantılı kararlar, görevler ve sohbetler burada bir arada.
        </p>
      </div>
      <button
        class="rounded-lg px-4 py-2 text-sm font-medium"
        style="background: var(--color-primary); color: var(--color-primary-contrast)"
        @click="showNewForm = !showNewForm"
      >
        + Yeni Dosya
      </button>
    </div>

    <form
      v-if="showNewForm"
      class="mb-6 flex flex-wrap items-end gap-3 rounded-xl border p-4"
      style="border-color: var(--color-border); background: var(--color-surface)"
      @submit.prevent="createMatter"
    >
      <div class="flex-1" style="min-width: 200px">
        <label class="mb-1 block text-xs font-medium">Dosya Başlığı</label>
        <input
          v-model="newTitle"
          required
          class="w-full rounded-lg border px-3 py-2 text-sm"
          style="border-color: var(--color-border); background: var(--color-bg)"
        />
      </div>
      <div class="flex-1" style="min-width: 160px">
        <label class="mb-1 block text-xs font-medium">Müvekkil (opsiyonel)</label>
        <input
          v-model="newClient"
          class="w-full rounded-lg border px-3 py-2 text-sm"
          style="border-color: var(--color-border); background: var(--color-bg)"
        />
      </div>
      <button
        type="submit"
        :disabled="creating"
        class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60"
        style="background: var(--color-primary); color: var(--color-primary-contrast)"
      >
        Oluştur
      </button>
    </form>

    <p v-if="!loading && !hasUyapMatters" class="mb-4 text-xs" style="color: var(--color-text-muted)">
      UYAP'a bağlı dosyalarınız otomatik olarak burada görünür (Ayarlar → UYAP Bağlantısı).
    </p>

    <div v-if="loading" class="py-16 text-center" style="color: var(--color-text-muted)">Yükleniyor…</div>

    <!-- One column per stage where there is room; on a phone the stages stack. -->
    <div v-else class="grid gap-4 md:overflow-x-auto md:[grid-template-columns:repeat(5,minmax(220px,1fr))]">
      <div v-for="stage in STAGES" :key="stage.key" class="min-w-0">
        <div class="mb-2 flex items-center justify-between px-1">
          <h2 class="text-xs font-semibold uppercase" style="color: var(--color-text-muted)">{{ stage.label }}</h2>
          <span class="text-xs" style="color: var(--color-text-muted)">{{ mattersInStage(stage.key).length }}</span>
        </div>
        <div class="space-y-2">
          <div
            v-for="matter in mattersInStage(stage.key)"
            :key="matter.id"
            class="rounded-xl border p-3 text-sm"
            style="border-color: var(--color-border); background: var(--color-surface)"
          >
            <router-link :to="{ name: 'matter-detail', params: { id: matter.id } }" class="mb-1 block font-medium hover:underline">
              {{ matter.title }}
            </router-link>
            <p v-if="matter.client_name" class="mb-2 text-xs" style="color: var(--color-text-muted)">{{ matter.client_name }}</p>
            <span
              v-if="matter.case_file"
              class="mb-2 inline-block rounded-full px-2 py-0.5 text-xs"
              style="background: var(--color-accent); color: white"
            >
              UYAP
            </span>
            <select
              :value="matter.stage"
              class="mt-2 w-full rounded-md border px-2 py-1 text-xs"
              style="border-color: var(--color-border); background: var(--color-bg)"
              @change="moveStage(matter, ($event.target as HTMLSelectElement).value as MatterStage)"
            >
              <option v-for="s in STAGES" :key="s.key" :value="s.key">{{ s.label }}</option>
            </select>
          </div>
          <div
            v-if="mattersInStage(stage.key).length === 0"
            class="rounded-xl border border-dashed p-3 text-center text-xs"
            style="border-color: var(--color-border); color: var(--color-text-muted)"
          >
            Boş
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
