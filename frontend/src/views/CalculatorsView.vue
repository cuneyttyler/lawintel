<script setup lang="ts">
import { ref } from 'vue'

import * as practiceApi from '@/api/practice'
import type { IcraHarciResult, NispiVekaletUcretiResult, YasalFaizResult } from '@/api/types'

const tab = ref<'vekalet' | 'faiz' | 'harc'>('vekalet')

// Nispi vekalet ücreti
const davaDegeri = ref<number | null>(null)
const vekaletResult = ref<NispiVekaletUcretiResult | null>(null)
const vekaletLoading = ref(false)

async function runVekalet() {
  if (!davaDegeri.value) return
  vekaletLoading.value = true
  try {
    vekaletResult.value = await practiceApi.calculateNispiVekaletUcreti(davaDegeri.value)
  } finally {
    vekaletLoading.value = false
  }
}

// Yasal faiz
const principal = ref<number | null>(null)
const rate = ref<number>(9)
const startDate = ref('')
const endDate = ref('')
const faizResult = ref<YasalFaizResult | null>(null)
const faizLoading = ref(false)

async function runFaiz() {
  if (!principal.value || !startDate.value || !endDate.value) return
  faizLoading.value = true
  try {
    faizResult.value = await practiceApi.calculateYasalFaiz(principal.value, rate.value, startDate.value, endDate.value)
  } finally {
    faizLoading.value = false
  }
}

// İcra harcı
const tutar = ref<number | null>(null)
const harcRate = ref<number>(4.55)
const harcResult = ref<IcraHarciResult | null>(null)
const harcLoading = ref(false)

async function runHarc() {
  if (!tutar.value) return
  harcLoading.value = true
  try {
    harcResult.value = await practiceApi.calculateIcraHarci(tutar.value, harcRate.value)
  } finally {
    harcLoading.value = false
  }
}

function formatTL(n: number) {
  return n.toLocaleString('tr-TR', { style: 'currency', currency: 'TRY' })
}
</script>

<template>
  <div class="mx-auto max-w-2xl px-4 py-8 sm:px-6">
    <h1 class="mb-1 text-2xl font-semibold">Hesaplama Araçları</h1>
    <p class="mb-4 text-sm" style="color: var(--color-text-muted)">Vekalet ücreti, yasal faiz ve icra harcı hesaplamaları.</p>

    <div
      class="mb-6 rounded-lg border px-3 py-2 text-xs"
      style="border-color: var(--color-border); background: var(--color-bg); color: var(--color-text-muted)"
    >
      ⚠️ Bu araçlardaki oran/tarife değerleri <strong>örnek/varsayılan</strong> değerlerdir, güncel yıla ait
      resmî Avukatlık Asgari Ücret Tarifesi veya ilgili faiz/harç oranı değildir. Hesaplama mantığı doğrudur;
      oranları her zaman Resmî Gazete'den veya güncel mevzuattan doğrulayıp gerekirse kendiniz girin.
    </div>

    <div class="mb-6 flex gap-1 rounded-lg border p-1" style="border-color: var(--color-border)">
      <button class="flex-1 rounded-md px-3 py-2 text-sm" :style="tab === 'vekalet' ? 'background: var(--color-primary); color: var(--color-primary-contrast)' : ''" @click="tab = 'vekalet'">Vekalet Ücreti</button>
      <button class="flex-1 rounded-md px-3 py-2 text-sm" :style="tab === 'faiz' ? 'background: var(--color-primary); color: var(--color-primary-contrast)' : ''" @click="tab = 'faiz'">Yasal Faiz</button>
      <button class="flex-1 rounded-md px-3 py-2 text-sm" :style="tab === 'harc' ? 'background: var(--color-primary); color: var(--color-primary-contrast)' : ''" @click="tab = 'harc'">İcra Harcı</button>
    </div>

    <form v-if="tab === 'vekalet'" class="space-y-3" @submit.prevent="runVekalet">
      <div>
        <label class="mb-1 block text-sm font-medium">Dava Değeri (TL)</label>
        <input v-model.number="davaDegeri" type="number" min="0" step="0.01" required class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-surface)" />
      </div>
      <button type="submit" :disabled="vekaletLoading" class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60" style="background: var(--color-primary); color: var(--color-primary-contrast)">Hesapla</button>

      <div v-if="vekaletResult" class="mt-4 rounded-xl border p-4" style="border-color: var(--color-border); background: var(--color-surface)">
        <p class="mb-2 text-lg font-semibold">{{ formatTL(vekaletResult.total_fee) }}</p>
        <table class="w-full text-xs">
          <thead><tr style="color: var(--color-text-muted)"><th class="text-left">Dilim</th><th class="text-left">Oran</th><th class="text-right">Tutar</th></tr></thead>
          <tbody>
            <tr v-for="(b, i) in vekaletResult.breakdown" :key="i">
              <td>{{ formatTL(b.from) }} – {{ formatTL(b.to) }}</td>
              <td>%{{ b.rate_percent }}</td>
              <td class="text-right">{{ formatTL(b.fee) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </form>

    <form v-if="tab === 'faiz'" class="space-y-3" @submit.prevent="runFaiz">
      <div>
        <label class="mb-1 block text-sm font-medium">Anapara (TL)</label>
        <input v-model.number="principal" type="number" min="0" step="0.01" required class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-surface)" />
      </div>
      <div>
        <label class="mb-1 block text-sm font-medium">Yıllık Faiz Oranı (%)</label>
        <input v-model.number="rate" type="number" min="0" step="0.01" required class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-surface)" />
      </div>
      <div class="flex gap-3">
        <div class="flex-1">
          <label class="mb-1 block text-sm font-medium">Başlangıç Tarihi</label>
          <input v-model="startDate" type="date" required class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-surface)" />
        </div>
        <div class="flex-1">
          <label class="mb-1 block text-sm font-medium">Bitiş Tarihi</label>
          <input v-model="endDate" type="date" required class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-surface)" />
        </div>
      </div>
      <button type="submit" :disabled="faizLoading" class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60" style="background: var(--color-primary); color: var(--color-primary-contrast)">Hesapla</button>

      <div v-if="faizResult" class="mt-4 rounded-xl border p-4 text-sm" style="border-color: var(--color-border); background: var(--color-surface)">
        <p>Gün sayısı: {{ faizResult.days }}</p>
        <p>Faiz tutarı: {{ formatTL(faizResult.interest) }}</p>
        <p class="text-lg font-semibold">Toplam: {{ formatTL(faizResult.total) }}</p>
      </div>
    </form>

    <form v-if="tab === 'harc'" class="space-y-3" @submit.prevent="runHarc">
      <div>
        <label class="mb-1 block text-sm font-medium">Tutar (TL)</label>
        <input v-model.number="tutar" type="number" min="0" step="0.01" required class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-surface)" />
      </div>
      <div>
        <label class="mb-1 block text-sm font-medium">Harç Oranı (%)</label>
        <input v-model.number="harcRate" type="number" min="0" step="0.01" required class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-surface)" />
      </div>
      <button type="submit" :disabled="harcLoading" class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60" style="background: var(--color-primary); color: var(--color-primary-contrast)">Hesapla</button>

      <div v-if="harcResult" class="mt-4 rounded-xl border p-4 text-sm" style="border-color: var(--color-border); background: var(--color-surface)">
        <p class="text-lg font-semibold">Harç: {{ formatTL(harcResult.harc) }}</p>
      </div>
    </form>
  </div>
</template>
