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

// The item whose folder, note and tags are being edited, and the draft values.
const editingId = ref<string | null>(null)
const editFolder = ref('')
const editNote = ref('')
const editTags = ref('')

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

async function renameFolder(folder: Folder) {
  const name = window.prompt('Klasörün yeni adı:', folder.name)?.trim()
  if (!name || name === folder.name) return
  folder.name = (await practiceApi.renameFolder(folder.id, name)).name
}

async function deleteFolder(folder: Folder) {
  const question = `"${folder.name}" klasörü silinsin mi? İçindeki belgeler kütüphanede kalır, yalnızca klasörsüz olur.`
  if (!window.confirm(question)) return
  await practiceApi.deleteFolder(folder.id)
  folders.value = folders.value.filter((f) => f.id !== folder.id)
  if (selectedFolder.value === folder.id) selectedFolder.value = null
  else await loadItems()
}

function startEdit(item: LibraryItem) {
  editingId.value = item.id
  editFolder.value = item.folder ?? ''
  editNote.value = item.note
  editTags.value = item.tags.join(', ')
}

async function saveEdit(item: LibraryItem) {
  const updated = await practiceApi.updateLibraryItem(item.id, {
    folder: editFolder.value || null,
    note: editNote.value.trim(),
    tags: editTags.value.split(',').map((t) => t.trim().replace(/^#/, '')).filter(Boolean),
  })
  editingId.value = null
  await loadFolders() // the counts moved
  // An item moved out of the folder being viewed no longer belongs in this list.
  if (selectedFolder.value && updated.folder !== selectedFolder.value) {
    items.value = items.value.filter((i) => i.id !== item.id)
  } else {
    Object.assign(item, updated)
  }
}

async function removeItem(id: string) {
  await practiceApi.removeFromLibrary(id)
  items.value = items.value.filter((i) => i.id !== id)
  await loadFolders()
}

watch(selectedFolder, loadItems)

onMounted(() => {
  loadFolders()
  loadItems()
})
</script>

<template>
  <div class="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-8 sm:px-6 md:flex-row">
    <aside class="shrink-0 md:w-56">
      <h1 class="mb-4 text-xl font-semibold">Kütüphane</h1>
      <button
        class="mb-2 flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm"
        :style="selectedFolder === null ? 'background: var(--color-bg); font-weight:500' : 'color: var(--color-text-muted)'"
        @click="selectedFolder = null"
      >
        📁 Tümü
      </button>
      <div
        v-for="f in folders"
        :key="f.id"
        class="group mb-1 flex items-center rounded-lg text-sm"
        :style="selectedFolder === f.id ? 'background: var(--color-bg); font-weight:500' : 'color: var(--color-text-muted)'"
      >
        <button class="flex min-w-0 flex-1 items-center justify-between gap-2 px-3 py-2 text-left" @click="selectedFolder = f.id">
          <span class="truncate">📁 {{ f.name }}</span>
          <span class="text-xs">{{ f.item_count }}</span>
        </button>
        <button
          type="button"
          class="shrink-0 px-1 text-xs opacity-0 focus:opacity-100 group-hover:opacity-100"
          :aria-label="`${f.name} klasörünü yeniden adlandır`" title="Yeniden adlandır"
          @click="renameFolder(f)"
        >
          ✎
        </button>
        <button
          type="button"
          class="shrink-0 pr-2 text-xs opacity-0 focus:opacity-100 group-hover:opacity-100"
          style="color: var(--color-danger)"
          :aria-label="`${f.name} klasörünü sil`" title="Sil"
          @click="deleteFolder(f)"
        >
          ✕
        </button>
      </div>

      <div v-if="showNewFolder" class="mt-2 flex gap-1">
        <input
          v-model="newFolderName"
          class="min-w-0 flex-1 rounded-lg border px-2 py-1 text-sm"
          style="border-color: var(--color-border); background: var(--color-surface)"
          placeholder="Klasör adı"
          aria-label="Yeni klasörün adı"
          @keyup.enter="createFolder"
        />
        <button
          class="rounded-lg px-2 text-sm" aria-label="Klasörü oluştur"
          style="background: var(--color-primary); color: var(--color-primary-contrast)" @click="createFolder"
        >
          ✓
        </button>
      </div>
      <button v-else class="mt-2 text-xs" style="color: var(--color-primary)" @click="showNewFolder = true">+ Yeni klasör</button>
    </aside>

    <div class="min-w-0 flex-1">
      <div v-if="loading" class="py-16 text-center" style="color: var(--color-text-muted)">Yükleniyor…</div>
      <div v-else-if="items.length === 0" class="py-16 text-center" style="color: var(--color-text-muted)">
        Bu klasörde kayıtlı belge yok. Bir kararın veya mevzuatın sayfasındaki "Kütüphaneye ekle" ile kaydedebilirsiniz.
      </div>
      <div v-else class="space-y-3">
        <div
          v-for="item in items"
          :key="item.id"
          class="rounded-xl border p-4"
          style="border-color: var(--color-border); background: var(--color-surface)"
        >
          <div class="mb-2 flex items-start justify-between gap-2">
            <DocumentCard :doc="item.document_detail" class="min-w-0 flex-1" />
            <div class="flex shrink-0 flex-col items-end gap-1 text-xs">
              <button style="color: var(--color-primary)" @click="startEdit(item)">Düzenle</button>
              <button style="color: var(--color-danger)" @click="removeItem(item.id)">Kaldır</button>
            </div>
          </div>

          <form v-if="editingId === item.id" class="space-y-2 text-sm" @submit.prevent="saveEdit(item)">
            <div>
              <label :for="`folder-${item.id}`" class="mb-1 block text-xs font-medium">Klasör</label>
              <select
                :id="`folder-${item.id}`" v-model="editFolder"
                class="w-full rounded-lg border px-2 py-1.5"
                style="border-color: var(--color-border); background: var(--color-bg)"
              >
                <option value="">Klasörsüz</option>
                <option v-for="f in folders" :key="f.id" :value="f.id">{{ f.name }}</option>
              </select>
            </div>
            <div>
              <label :for="`note-${item.id}`" class="mb-1 block text-xs font-medium">Not</label>
              <textarea
                :id="`note-${item.id}`" v-model="editNote" rows="2"
                class="w-full rounded-lg border px-2 py-1.5"
                style="border-color: var(--color-border); background: var(--color-bg)"
              />
            </div>
            <div>
              <label :for="`tags-${item.id}`" class="mb-1 block text-xs font-medium">Etiketler (virgülle ayırın)</label>
              <input
                :id="`tags-${item.id}`" v-model="editTags"
                class="w-full rounded-lg border px-2 py-1.5"
                style="border-color: var(--color-border); background: var(--color-bg)"
              />
            </div>
            <button
              type="submit" class="rounded-lg px-3 py-1.5 text-xs font-medium"
              style="background: var(--color-primary); color: var(--color-primary-contrast)"
            >
              Kaydet
            </button>
            <button type="button" class="ml-2 text-xs" style="color: var(--color-text-muted)" @click="editingId = null">Vazgeç</button>
          </form>
          <template v-else>
            <p v-if="item.note" class="whitespace-pre-line rounded-lg px-3 py-2 text-sm" style="background: var(--color-bg)">📝 {{ item.note }}</p>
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
          </template>
        </div>
      </div>
    </div>
  </div>
</template>
