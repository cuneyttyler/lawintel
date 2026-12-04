<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import client from '@/api/client'

interface Day { date: string; access: number; search: number; chat: number }
interface Stats {
  num_users: number
  new_users: number
  days: number
  totals: { access: number; search: number; chat: number }
  today: Day | null
  daily: Day[]
}

const stats = ref<Stats | null>(null)
const days = ref(14)
const loading = ref(false)
const error = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    stats.value = (await client.get<Stats>('/auth/admin/usage-stats/', { params: { days: days.value } })).data
  } catch {
    error.value = 'İstatistikler yüklenemedi.'
  } finally {
    loading.value = false
  }
}

const cards = computed(() =>
  stats.value
    ? [
        { label: 'Kullanıcı sayısı', value: stats.value.num_users, sub: `+${stats.value.new_users} (son ${stats.value.days} gün)` },
        { label: 'Web erişimi', value: stats.value.totals.access, sub: `bugün ${stats.value.today?.access ?? 0}` },
        { label: 'Arama', value: stats.value.totals.search, sub: `bugün ${stats.value.today?.search ?? 0}` },
        { label: 'AI sohbet', value: stats.value.totals.chat, sub: `bugün ${stats.value.today?.chat ?? 0}` },
      ]
    : [],
)

onMounted(load)
</script>

<template>
  <div>
    <div class="mb-4 flex items-center gap-3">
      <label class="text-sm">Dönem</label>
      <select v-model.number="days" class="rounded border px-2 py-1 text-sm" @change="load">
        <option :value="7">7 gün</option>
        <option :value="14">14 gün</option>
        <option :value="30">30 gün</option>
        <option :value="90">90 gün</option>
      </select>
    </div>
    <p v-if="error" class="text-sm text-red-600">{{ error }}</p>
    <p v-else-if="loading && !stats" class="text-sm">Yükleniyor...</p>
    <template v-if="stats">
      <div class="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div v-for="c in cards" :key="c.label" class="rounded-xl border p-4" style="border-color: var(--color-border)">
          <div class="text-xs" style="color: var(--color-text-muted)">{{ c.label }}</div>
          <div class="text-2xl font-semibold">{{ c.value }}</div>
          <div class="text-xs" style="color: var(--color-text-muted)">{{ c.sub }}</div>
        </div>
      </div>
      <table class="w-full text-sm">
        <thead>
          <tr class="border-b text-left" style="border-color: var(--color-border)">
            <th class="py-2">Tarih</th><th>Web erişimi</th><th>Arama</th><th>AI sohbet</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in [...stats.daily].reverse()" :key="d.date" class="border-b" style="border-color: var(--color-border)">
            <td class="py-2">{{ d.date }}</td><td>{{ d.access }}</td><td>{{ d.search }}</td><td>{{ d.chat }}</td>
          </tr>
        </tbody>
      </table>
    </template>
  </div>
</template>
