<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import * as practiceApi from '@/api/practice'
import type { Deadline, DeadlineRule, Matter } from '@/api/types'

const deadlines = ref<Deadline[]>([])
const matters = ref<Matter[]>([])
const rules = ref<DeadlineRule[]>([])
const loading = ref(true)
const filter = ref<'pending' | 'all'>('pending')

const showManualForm = ref(false)
const manualTitle = ref('')
const manualDate = ref('')
const manualMatter = ref('')

const showRuleForm = ref(false)
const ruleKey = ref('')
const ruleBaseDate = ref('')
const ruleMatter = ref('')

async function load() {
  loading.value = true
  try {
    const [d, m, r] = await Promise.all([practiceApi.listDeadlines(), practiceApi.listMatters(), practiceApi.listDeadlineRules()])
    deadlines.value = d
    matters.value = m
    rules.value = r
  } finally {
    loading.value = false
  }
}

const visibleDeadlines = computed(() =>
  filter.value === 'pending' ? deadlines.value.filter((d) => d.status === 'pending') : deadlines.value,
)

function matterTitle(matterId: string | null) {
  return matters.value.find((m) => m.id === matterId)?.title ?? ''
}

function daysUntil(dueDate: string) {
  const diff = Math.ceil((new Date(dueDate).getTime() - Date.now()) / 86_400_000)
  return diff
}

async function createManual() {
  if (!manualTitle.value.trim() || !manualDate.value) return
  const deadline = await practiceApi.createDeadline({
    title: manualTitle.value.trim(), due_date: manualDate.value, matter: manualMatter.value || null,
  })
  deadlines.value.push(deadline)
  deadlines.value.sort((a, b) => a.due_date.localeCompare(b.due_date))
  manualTitle.value = ''
  manualDate.value = ''
  manualMatter.value = ''
  showManualForm.value = false
}

async function createFromRule() {
  if (!ruleKey.value || !ruleBaseDate.value) return
  const deadline = await practiceApi.createDeadlineFromRule({
    rule_key: ruleKey.value, base_date: ruleBaseDate.value, matter: ruleMatter.value || null,
  })
  deadlines.value.push(deadline)
  deadlines.value.sort((a, b) => a.due_date.localeCompare(b.due_date))
  ruleKey.value = ''
  ruleBaseDate.value = ''
  ruleMatter.value = ''
  showRuleForm.value = false
}

async function markStatus(deadline: Deadline, status: Deadline['status']) {
  const updated = await practiceApi.updateDeadlineStatus(deadline.id, status)
  const idx = deadlines.value.findIndex((d) => d.id === deadline.id)
  if (idx !== -1) deadlines.value[idx] = updated
}

onMounted(load)
</script>

<template>
  <div class="mx-auto max-w-3xl px-4 py-8 sm:px-6">
    <h1 class="mb-1 text-2xl font-semibold">Görevler ve Süreler</h1>
    <p class="mb-2 text-sm" style="color: var(--color-text-muted)">
      UYAP'tan senkronize edilen duruşmalar, elle eklediğiniz görevler ve kural bazlı hesaplanan süreler burada
      listelenir. Duruşma görevleri UYAP'taki tarih değiştiğinde kendiliğinden güncellenir.
    </p>
    <div
      class="mb-6 rounded-lg border px-3 py-2 text-xs"
      style="border-color: var(--color-border); background: var(--color-bg); color: var(--color-text-muted)"
    >
      ⚠️ Kural bazlı hesaplanan süreler yaygın varsayılan istatistiklere dayanır; bu bir hatırlatmadır, kesin
      süre için ilgili mevzuatı ve istisnaları mutlaka doğrulayın. Bu araç bir sistem-of-record değildir.
    </div>

    <div class="mb-4 flex flex-wrap items-center gap-2">
      <div class="flex gap-1 rounded-lg border p-1" style="border-color: var(--color-border)">
        <button
          class="rounded-md px-3 py-1 text-xs"
          :style="filter === 'pending' ? 'background: var(--color-primary); color: var(--color-primary-contrast)' : ''"
          @click="filter = 'pending'"
        >
          Bekleyenler
        </button>
        <button
          class="rounded-md px-3 py-1 text-xs"
          :style="filter === 'all' ? 'background: var(--color-primary); color: var(--color-primary-contrast)' : ''"
          @click="filter = 'all'"
        >
          Tümü
        </button>
      </div>
      <div class="flex-1"></div>
      <button class="rounded-lg border px-3 py-1.5 text-xs font-medium" style="border-color: var(--color-border)" @click="showManualForm = !showManualForm">
        + Manuel Görev
      </button>
      <button class="rounded-lg border px-3 py-1.5 text-xs font-medium" style="border-color: var(--color-border)" @click="showRuleForm = !showRuleForm">
        + Kural Bazlı Süre
      </button>
    </div>

    <form
      v-if="showManualForm"
      class="mb-4 flex flex-wrap items-end gap-2 rounded-xl border p-4"
      style="border-color: var(--color-border); background: var(--color-surface)"
      @submit.prevent="createManual"
    >
      <div class="flex-1" style="min-width: 160px">
        <label class="mb-1 block text-xs font-medium">Başlık</label>
        <input v-model="manualTitle" required class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-bg)" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">Tarih</label>
        <input v-model="manualDate" type="date" required class="rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-bg)" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">Dosya (opsiyonel)</label>
        <select v-model="manualMatter" class="rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-bg)">
          <option value="">—</option>
          <option v-for="m in matters" :key="m.id" :value="m.id">{{ m.title }}</option>
        </select>
      </div>
      <button type="submit" class="rounded-lg px-4 py-2 text-sm font-medium" style="background: var(--color-primary); color: var(--color-primary-contrast)">Ekle</button>
    </form>

    <form
      v-if="showRuleForm"
      class="mb-4 flex flex-wrap items-end gap-2 rounded-xl border p-4"
      style="border-color: var(--color-border); background: var(--color-surface)"
      @submit.prevent="createFromRule"
    >
      <div class="flex-1" style="min-width: 200px">
        <label class="mb-1 block text-xs font-medium">Süre Kuralı</label>
        <select v-model="ruleKey" required class="w-full rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-bg)">
          <option value="" disabled>Seçiniz</option>
          <option v-for="r in rules" :key="r.key" :value="r.key">{{ r.name }} ({{ r.offset_days }} gün)</option>
        </select>
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">Başlangıç Tarihi ({{ rules.find(r => r.key === ruleKey)?.base_event || 'Tebliğ' }})</label>
        <input v-model="ruleBaseDate" type="date" required class="rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-bg)" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">Dosya (opsiyonel)</label>
        <select v-model="ruleMatter" class="rounded-lg border px-3 py-2 text-sm" style="border-color: var(--color-border); background: var(--color-bg)">
          <option value="">—</option>
          <option v-for="m in matters" :key="m.id" :value="m.id">{{ m.title }}</option>
        </select>
      </div>
      <button type="submit" class="rounded-lg px-4 py-2 text-sm font-medium" style="background: var(--color-primary); color: var(--color-primary-contrast)">Hesapla ve Ekle</button>
    </form>
    <p v-if="showRuleForm && ruleKey" class="mb-4 -mt-2 text-xs" style="color: var(--color-text-muted)">
      {{ rules.find((r) => r.key === ruleKey)?.description }}
    </p>

    <div v-if="loading" class="py-16 text-center" style="color: var(--color-text-muted)">Yükleniyor…</div>
    <div v-else-if="visibleDeadlines.length === 0" class="py-16 text-center" style="color: var(--color-text-muted)">Görev yok.</div>
    <div v-else class="space-y-2">
      <div
        v-for="d in visibleDeadlines"
        :key="d.id"
        class="flex items-center justify-between rounded-xl border p-3 text-sm"
        style="border-color: var(--color-border); background: var(--color-surface)"
        :style="d.status !== 'pending' ? 'opacity: 0.55' : ''"
      >
        <div class="min-w-0">
          <div class="flex items-center gap-2">
            <span class="font-medium">{{ d.title }}</span>
            <span v-if="d.source === 'rule'" class="rounded-full px-1.5 py-0.5 text-xs" style="background: var(--color-bg); color: var(--color-text-muted)">kural</span>
            <span v-if="d.source === 'auto'" class="rounded-full px-1.5 py-0.5 text-xs" style="background: var(--color-bg); color: var(--color-text-muted)">UYAP</span>
          </div>
          <p class="text-xs" style="color: var(--color-text-muted)">
            {{ d.due_date }}
            <template v-if="d.status === 'pending'">
              — {{ daysUntil(d.due_date) >= 0 ? `${daysUntil(d.due_date)} gün kaldı` : `${-daysUntil(d.due_date)} gün geçti` }}
            </template>
            <template v-if="matterTitle(d.matter)"> · {{ matterTitle(d.matter) }}</template>
          </p>
        </div>
        <div v-if="d.status === 'pending'" class="flex shrink-0 gap-1">
          <button class="rounded-md border px-2 py-1 text-xs" style="border-color: var(--color-border)" @click="markStatus(d, 'done')">✓ Tamam</button>
          <button class="rounded-md border px-2 py-1 text-xs" style="border-color: var(--color-border)" @click="markStatus(d, 'dismissed')">✕</button>
        </div>
      </div>
    </div>
  </div>
</template>
