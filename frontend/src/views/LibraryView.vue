<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'

import * as practiceApi from '@/api/practice'
import type { Folder, LibraryItem } from '@/api/types'
import DocumentCard from '@/components/DocumentCard.vue'

const folders = ref<Folder[]>([])
const items = ref<LibraryItem[]>([])
const selectedFolder = ref<string | null>(null)
const loading = ref(true)
const showNewFolder = ref(false)
const newFolderName = ref('')

async function loadFolders() {
  folders.value = await practiceApi.listFolders()
}

async function loadItems() {
  loading.value = true
  try {
    items.value = await practiceApi.listLibraryItems(selectedFolder.value ?? undefined)
  } finally {
    loading.value = false
  }
}

async function createFolder() {
  if (!newFolderName.value.trim()) return
  const folder = await practiceApi.createFolder(newFolderName.value.trim())
  folders.value.push(folder)
  newFolderName.value = ''
  showNewFolder.value = false
}

async function removeItem(id: string) {
  await practiceApi.removeFromLibrary(id)
  items.value = items.value.filter((i) => i.id !== id)
}

watch(selectedFolder, loadItems)

onMounted(() => {
  loadFolders()
  loadItems()
})
</script>

<template>
  <div class="mx-auto flex max-w-6xl gap-6 px-6 py-8">
    <aside class="w-56 shrink-0">
      <h1 class="mb-4 text-xl font-semibold">Kütüphane</h1>
      <button
        class="mb-2 flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm"
        :style="selectedFolder === null ? 'background: var(--color-bg); font-weight:500' : 'color: var(--color-text-muted)'"
        @click="selectedFolder = null"
      >
        📁 Tümü
      </button>
      <button
        v-for="f in folders"
        :key="f.id"
        class="mb-1 flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm"
        :style="selectedFolder === f.id ? 'background: var(--color-bg); font-weight:500' : 'color: var(--color-text-muted)'"
        @click="selectedFolder = f.id"
      >
        <span class="truncate">📁 {{ f.name }}</span>
        <span class="text-xs">{{ f.item_count }}</span>
      </button>

      <div v-if="showNewFolder" class="mt-2 flex gap-1">
        <input
          v-model="newFolderName"
          class="min-w-0 flex-1 rounded-lg border px-2 py-1 text-sm"
          style="border-color: var(--color-border); background: var(--color-surface)"
          placeholder="Klasör adı"
          @keyup.enter="createFolder"
        />
        <button class="rounded-lg px-2 text-sm" style="background: var(--color-primary); color: var(--color-primary-contrast)" @click="createFolder">✓</button>
      </div>
      <button v-else class="mt-2 text-xs" style="color: var(--color-primary)" @click="showNewFolder = true">+ Yeni klasör</button>
    </aside>

    <div class="min-w-0 flex-1">
      <div v-if="loading" class="py-16 text-center" style="color: var(--color-text-muted)">Yükleniyor…</div>
      <div v-else-if="items.length === 0" class="py-16 text-center" style="color: var(--color-text-muted)">
        Bu klasörde kayıtlı belge yok. Karar Arama'dan veya bir kararın detay sayfasından "Kütüphaneye ekle" ile kaydedebilirsiniz.
      </div>
      <div v-else class="space-y-3">
        <div
          v-for="item in items"
          :key="item.id"
          class="rounded-xl border p-4"
          style="border-color: var(--color-border); background: var(--color-surface)"
        >
          <div class="mb-2 flex items-start justify-between gap-2">
            <DocumentCard :doc="item.document_detail" class="flex-1" />
            <button class="shrink-0 text-xs" style="color: var(--color-danger)" @click="removeItem(item.id)">Kaldır</button>
          </div>
          <p v-if="item.note" class="rounded-lg px-3 py-2 text-sm" style="background: var(--color-bg)">📝 {{ item.note }}</p>
          <div v-if="item.tags.length" class="mt-2 flex flex-wrap gap-1">
            <span
              v-for="tag in item.tags"
              :key="tag"
              class="rounded-full px-2 py-0.5 text-xs"
              style="background: var(--color-bg); color: var(--color-text-muted)"
            >
              #{{ tag }}
            </span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
