<template>
  <div class="max-w-4xl mx-auto py-8 px-4">
    <div class="flex items-center justify-between mb-6">
      <div>
        <h1 class="text-2xl font-semibold text-gray-900">Arama Geçmişi</h1>
        <p class="text-sm text-gray-500 mt-1">
          Karar arama ve mevzuat arama geçmişinizi ayrı sekmelerde görüntüleyin.
        </p>
      </div>
      <button
        v-if="items.length > 0"
        type="button"
        class="px-3 py-1.5 text-sm font-medium text-red-600 border border-red-200 rounded-lg hover:bg-red-50 transition"
        :disabled="clearing"
        @click="clearHistory"
      >
        {{ clearing ? 'Temizleniyor...' : 'Geçmişi Temizle' }}
      </button>
    </div>

    <div class="flex border-b border-gray-200 mb-6 gap-6">
      <button
        type="button"
        class="pb-3 text-sm font-medium border-b-2 transition"
        :class="
          activeTab === 'karar'
            ? 'border-indigo-600 text-indigo-600'
            : 'border-transparent text-gray-500 hover:text-gray-700'
        "
        @click="switchTab('karar')"
      >
        Karar Arama
      </button>
      <button
        type="button"
        class="pb-3 text-sm font-medium border-b-2 transition"
        :class="
          activeTab === 'mevzuat'
            ? 'border-indigo-600 text-indigo-600'
            : 'border-transparent text-gray-500 hover:text-gray-700'
        "
        @click="switchTab('mevzuat')"
      >
        Mevzuat Arama
      </button>
    </div>

    <div v-if="loading" class="py-12 text-center text-sm text-gray-500">
      Yükleniyor...
    </div>

    <div
      v-else-if="items.length === 0"
      class="py-12 text-center bg-gray-50 rounded-xl border border-dashed border-gray-200 text-sm text-gray-500"
    >
      {{
        activeTab === 'karar'
          ? 'Henüz karar arama geçmişiniz bulunmuyor.'
          : 'Henüz mevzuat arama geçmişiniz bulunmuyor.'
      }}
    </div>

    <ul v-else class="divide-y divide-gray-100 bg-white rounded-xl border border-gray-200">
      <li
        v-for="item in items"
        :key="item.id"
        class="p-4 hover:bg-gray-50 transition flex items-center justify-between gap-4"
      >
        <div class="min-w-0">
          <button
            type="button"
            class="text-left font-medium text-indigo-600 hover:text-indigo-800 truncate block"
            @click="runAgain(item)"
          >
            {{ item.query }}
          </button>
          <div class="text-xs text-gray-500 mt-1 flex items-center gap-3">
            <span>{{ formatDate(item.created_at) }}</span>
            <span>{{ item.result_count }} sonuç</span>
          </div>
        </div>
        <button
          type="button"
          class="shrink-0 px-3 py-1.5 text-xs font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-md transition"
          @click="runAgain(item)"
        >
          Tekrar Ara
        </button>
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import client from '@/api/client'

interface SearchHistoryItem {
  id: string
  kind: 'karar' | 'mevzuat'
  query: string
  filters: Record<string, string>
  result_count: number
  created_at: string
}

const router = useRouter()
const activeTab = ref<'karar' | 'mevzuat'>('karar')
const items = ref<SearchHistoryItem[]>([])
const loading = ref(false)
const clearing = ref(false)

async function fetchHistory() {
  loading.value = true
  try {
    const { data } = await client.get<{ results: SearchHistoryItem[] }>('/documents/search-history/', {
      params: { kind: activeTab.value },
    })
    items.value = data.results || []
  } catch {
    items.value = []
  } finally {
    loading.value = false
  }
}

function switchTab(tab: 'karar' | 'mevzuat') {
  if (activeTab.value === tab) return
  activeTab.value = tab
  fetchHistory()
}

async function clearHistory() {
  clearing.value = true
  try {
    await client.delete('/documents/search-history/', {
      params: { kind: activeTab.value },
    })
    items.value = []
  } finally {
    clearing.value = false
  }
}

function runAgain(item: SearchHistoryItem) {
  const path = item.kind === 'mevzuat' ? '/mevzuat' : '/arama'
  router.push({ path, query: { q: item.query, ...item.filters } })
}

function formatDate(iso: string) {
  return new Date(iso).toLocaleString('tr-TR')
}

onMounted(fetchHistory)
</script>
