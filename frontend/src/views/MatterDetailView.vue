<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import * as chatApi from '@/api/chat'
import client from '@/api/client'
import * as practiceApi from '@/api/practice'
import type { CaseFile, Deadline, Matter, MatterDetail } from '@/api/types'

const props = defineProps<{ id: string }>()
const router = useRouter()

const matter = ref<MatterDetail | null>(null)
const caseFile = ref<CaseFile | null>(null)
const deadlines = ref<Deadline[]>([])
const loading = ref(true)
const startingChat = ref(false)
const editingNotes = ref(false)
const notesDraft = ref('')

// Editing the matter's own details.
const editing = ref(false)
const titleDraft = ref('')
const clientDraft = ref('')

function startEdit() {
  if (!matter.value) return
  titleDraft.value = matter.value.title
  clientDraft.value = matter.value.client_name
  editing.value = true
}

async function saveEdit() {
  if (!matter.value || !titleDraft.value.trim()) return
  const updated = await practiceApi.updateMatter(matter.value.id, {
    title: titleDraft.value.trim(), client_name: clientDraft.value.trim(),
  })
  matter.value = { ...matter.value, ...updated }
  editing.value = false
}

async function removeMatter() {
  if (!matter.value) return
  const question =
    `"${matter.value.title}" dosyası silinsin mi? Dosyanın görevleri ve bağlantıları da silinir. ` +
    'UYAP dosyasının kendisi ve kütüphanenizdeki kararlar etkilenmez.'
  if (!window.confirm(question)) return
  await practiceApi.deleteMatter(matter.value.id)
  router.replace({ name: 'matters' })
}

// Merging this matter into another one the lawyer already keeps.
const otherMatters = ref<Matter[]>([])
const mergeTarget = ref('')
const merging = ref(false)
const mergeError = ref('')

async function load() {
  loading.value = true
  try {
    matter.value = await practiceApi.getMatter(props.id)
    notesDraft.value = matter.value.notes
    deadlines.value = await practiceApi.listDeadlines(props.id)
    if (matter.value.case_file) {
      const res = await client.get<CaseFile>(`/uyap/case-files/${matter.value.case_file}/`)
      caseFile.value = res.data
      otherMatters.value = (await practiceApi.listMatters()).filter((m) => m.id !== props.id && !m.case_file)
    }
  } finally {
    loading.value = false
  }
}

async function merge() {
  const target = otherMatters.value.find((m) => m.id === mergeTarget.value)
  if (!target || !matter.value) return
  const question =
    `"${matter.value.title}" dosyası "${target.title}" dosyasıyla birleştirilsin mi? ` +
    'UYAP bağlantısı, görevler, bağlantılı kararlar, sohbetler ve notlar oraya taşınır; bu dosya silinir.'
  if (!window.confirm(question)) return
  merging.value = true
  mergeError.value = ''
  try {
    await practiceApi.mergeMatter(props.id, target.id)
    router.replace({ name: 'matter-detail', params: { id: target.id } })
  } catch {
    mergeError.value = 'Dosyalar birleştirilemedi.'
  } finally {
    merging.value = false
  }
}

async function askAboutMatter() {
  startingChat.value = true
  try {
    const session = await chatApi.createSession(undefined, props.id)
    router.push({ name: 'chat', params: { id: session.id } })
  } finally {
    startingChat.value = false
  }
}

async function saveNotes() {
  if (!matter.value) return
  matter.value = { ...matter.value, ...(await practiceApi.updateMatter(matter.value.id, { notes: notesDraft.value })) }
  editingNotes.value = false
}

const stageLabels: Record<string, string> = {
  on_inceleme: 'Ön İnceleme', dilekce_hazirligi: 'Dilekçe Hazırlığı',
  durusma_bekleniyor: 'Duruşma Bekleniyor', karar: 'Karar', kapanis: 'Kapanış',
}

onMounted(load)
// Going from one matter to another (after a merge, or from a notification)
// reuses this component, so the route change has to trigger the reload.
watch(() => props.id, () => {
  caseFile.value = null
  otherMatters.value = []
  mergeTarget.value = ''
  editingNotes.value = false
  load()
})
</script>

<template>
  <div class="mx-auto max-w-3xl px-4 py-8 sm:px-6">
    <router-link to="/dosyalarim" class="mb-4 inline-block text-sm" style="color: var(--color-primary)">
      ← Dosyalarıma dön
    </router-link>

    <div v-if="loading" class="py-16 text-center" style="color: var(--color-text-muted)">Yükleniyor…</div>

    <template v-else-if="matter">
      <div class="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div class="min-w-0">
          <span
            class="mb-2 inline-block rounded-full px-2 py-0.5 text-xs font-medium"
            style="background: var(--color-primary); color: var(--color-primary-contrast)"
          >
            {{ stageLabels[matter.stage] }}
          </span>
          <form v-if="editing" class="space-y-2" @submit.prevent="saveEdit">
            <input
              v-model="titleDraft" required aria-label="Dosya başlığı"
              class="block w-full rounded-lg border px-3 py-1.5 text-base font-semibold"
              style="border-color: var(--color-border); background: var(--color-surface)"
            />
            <input
              v-model="clientDraft" aria-label="Müvekkil" placeholder="Müvekkil"
              class="block w-full rounded-lg border px-3 py-1.5 text-sm"
              style="border-color: var(--color-border); background: var(--color-surface)"
            />
            <button
              type="submit" class="rounded-lg px-3 py-1.5 text-xs font-medium"
              style="background: var(--color-primary); color: var(--color-primary-contrast)"
            >
              Kaydet
            </button>
            <button type="button" class="ml-2 text-xs" style="color: var(--color-text-muted)" @click="editing = false">Vazgeç</button>
          </form>
          <template v-else>
            <h1 class="text-xl font-semibold">{{ matter.title }}</h1>
            <p v-if="matter.client_name" class="text-sm" style="color: var(--color-text-muted)">{{ matter.client_name }}</p>
            <p class="mt-1 text-xs">
              <button style="color: var(--color-primary)" @click="startEdit">Düzenle</button>
              <button class="ml-3" style="color: var(--color-danger)" @click="removeMatter">Dosyayı sil</button>
            </p>
          </template>
        </div>
        <button
          :disabled="startingChat"
          class="shrink-0 rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
          @click="askAboutMatter"
        >
          {{ startingChat ? 'Başlatılıyor…' : '💬 Bu dosya hakkında soru sor' }}
        </button>
      </div>

      <section v-if="caseFile" class="mb-6 rounded-xl border p-4" style="border-color: var(--color-border); background: var(--color-surface)">
        <h2 class="mb-2 text-sm font-semibold">UYAP Dosya Bilgisi</h2>
        <dl class="grid grid-cols-2 gap-2 text-sm">
          <div><dt class="text-xs" style="color: var(--color-text-muted)">Dosya No</dt><dd>{{ caseFile.uyap_dosya_no }}</dd></div>
          <div><dt class="text-xs" style="color: var(--color-text-muted)">Mahkeme</dt><dd>{{ caseFile.mahkeme }}</dd></div>
          <div v-if="caseFile.dosya_turu">
            <dt class="text-xs" style="color: var(--color-text-muted)">Dosya Türü</dt><dd>{{ caseFile.dosya_turu }}</dd>
          </div>
          <div>
            <dt class="text-xs" style="color: var(--color-text-muted)">Son senkron</dt>
            <dd>{{ new Date(caseFile.last_synced_at).toLocaleString('tr-TR') }}</dd>
          </div>
        </dl>
        <div v-if="caseFile.taraflar.length" class="mt-3">
          <h3 class="mb-1 text-xs font-semibold" style="color: var(--color-text-muted)">Taraflar</h3>
          <p v-for="(t, i) in caseFile.taraflar" :key="i" class="text-sm">
            <span v-if="t.rol" style="color: var(--color-text-muted)">{{ t.rol }}:</span> {{ t.ad }}
          </p>
        </div>
        <div v-if="caseFile.hearings.length" class="mt-3">
          <h3 class="mb-1 text-xs font-semibold" style="color: var(--color-text-muted)">Duruşmalar</h3>
          <p v-for="h in caseFile.hearings" :key="h.id" class="text-sm">
            {{ new Date(h.hearing_date).toLocaleString('tr-TR') }}<template v-if="h.note"> — {{ h.note }}</template>
          </p>
        </div>
        <div v-if="caseFile.events.length" class="mt-3">
          <h3 class="mb-1 text-xs font-semibold" style="color: var(--color-text-muted)">Safahat</h3>
          <p v-for="e in caseFile.events" :key="e.id" class="text-sm">
            <span style="color: var(--color-text-muted)">
              {{ e.event_date ? new Date(e.event_date).toLocaleDateString('tr-TR') : '—' }}
            </span>
            {{ e.description }}
          </p>
        </div>
        <div v-if="caseFile.synced_documents.length" class="mt-3">
          <h3 class="mb-1 text-xs font-semibold" style="color: var(--color-text-muted)">Senkronize Evrak</h3>
          <p v-for="d in caseFile.synced_documents" :key="d.id" class="text-sm">
            {{ d.title }}
            <span v-if="!d.has_text" class="text-xs" style="color: var(--color-text-muted)" title="Bu evrakın metni okunamadı; AI Sohbet onu kaynak olarak kullanamaz.">
              (metin yok)
            </span>
          </p>
        </div>

        <div v-if="otherMatters.length" class="mt-4 border-t pt-3" style="border-color: var(--color-border)">
          <label for="merge-target" class="mb-1 block text-xs font-semibold" style="color: var(--color-text-muted)">
            Bu dava için zaten bir dosyanız var mı? Birleştirin:
          </label>
          <div class="flex flex-wrap gap-2">
            <select
              id="merge-target"
              v-model="mergeTarget"
              class="min-w-0 flex-1 rounded-lg border px-2 py-1.5 text-sm"
              style="border-color: var(--color-border); background: var(--color-bg)"
            >
              <option value="" disabled>Dosya seçin</option>
              <option v-for="m in otherMatters" :key="m.id" :value="m.id">{{ m.title }}</option>
            </select>
            <button
              type="button"
              class="rounded-lg border px-3 py-1.5 text-sm disabled:opacity-50"
              style="border-color: var(--color-border)"
              :disabled="!mergeTarget || merging"
              @click="merge"
            >
              Birleştir
            </button>
          </div>
          <p v-if="mergeError" class="mt-1 text-xs" style="color: var(--color-danger)">{{ mergeError }}</p>
        </div>
      </section>

      <section class="mb-6 rounded-xl border p-4" style="border-color: var(--color-border); background: var(--color-surface)">
        <div class="mb-2 flex items-center justify-between">
          <h2 class="text-sm font-semibold">Görevler / Süreler</h2>
          <router-link :to="{ name: 'tasks' }" class="text-xs" style="color: var(--color-primary)">Tümünü gör →</router-link>
        </div>
        <p v-if="deadlines.length === 0" class="text-sm" style="color: var(--color-text-muted)">Bu dosya için görev eklenmemiş.</p>
        <ul v-else class="space-y-1 text-sm">
          <li v-for="d in deadlines" :key="d.id" class="flex items-center justify-between">
            <span>{{ d.title }}</span>
            <span style="color: var(--color-text-muted)">{{ d.due_date }}</span>
          </li>
        </ul>
      </section>

      <section class="mb-6 rounded-xl border p-4" style="border-color: var(--color-border); background: var(--color-surface)">
        <div class="mb-2 flex items-center justify-between">
          <h2 class="text-sm font-semibold">Notlar</h2>
          <button v-if="!editingNotes" class="text-xs" style="color: var(--color-primary)" @click="editingNotes = true">Düzenle</button>
        </div>
        <textarea
          v-if="editingNotes"
          v-model="notesDraft"
          rows="4"
          class="mb-2 w-full rounded-lg border px-3 py-2 text-sm"
          style="border-color: var(--color-border); background: var(--color-bg)"
        />
        <button
          v-if="editingNotes"
          class="rounded-lg px-3 py-1.5 text-xs font-medium"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
          @click="saveNotes"
        >
          Kaydet
        </button>
        <p v-else class="whitespace-pre-line text-sm" style="color: var(--color-text-muted)">{{ matter.notes || 'Not eklenmemiş.' }}</p>
      </section>

      <section v-if="matter.links.length" class="rounded-xl border p-4" style="border-color: var(--color-border); background: var(--color-surface)">
        <h2 class="mb-2 text-sm font-semibold">Bağlantılı Kararlar</h2>
        <ul class="space-y-1 text-sm">
          <li v-for="link in matter.links" :key="link.id">
            <router-link
              v-if="link.document_detail"
              :to="{ name: 'document-detail', params: { id: link.document } }"
              style="color: var(--color-primary)"
            >
              {{ link.document_detail.title }}
            </router-link>
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>
