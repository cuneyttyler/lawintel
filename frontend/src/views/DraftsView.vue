<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import client from '@/api/client'
import * as practiceApi from '@/api/practice'
import type { CaseFile, Draft, Matter, PetitionTemplate } from '@/api/types'

const router = useRouter()

const drafts = ref<Draft[]>([])
const templates = ref<PetitionTemplate[]>([])
const matters = ref<Matter[]>([])
const loading = ref(true)

// The "new petition" form.
const templateKey = ref('')
const matterId = ref('')
const title = ref('')
const values = ref<Record<string, string>>({})
const creating = ref(false)
const error = ref('')

const FIELD_LABELS: Record<string, string> = {
  mahkeme_adi: 'Mahkeme', davaci_adi: 'Davacı', davali_adi: 'Davalı', konu: 'Konu',
  aciklama: 'Açıklamalar', deliller: 'Deliller', talep_sonuc: 'Sonuç ve istem', tarih: 'Tarih',
}
const LONG_FIELDS = new Set(['aciklama', 'deliller', 'talep_sonuc'])

const template = computed(() => templates.value.find((t) => t.key === templateKey.value))

async function load() {
  loading.value = true
  try {
    const [d, t, m] = await Promise.all([practiceApi.listDrafts(), practiceApi.listTemplates(), practiceApi.listMatters()])
    drafts.value = d
    templates.value = t
    matters.value = m
  } finally {
    loading.value = false
  }
}

// Choosing a template resets the fields to that template's; the date is always filled.
watch(templateKey, () => {
  const fresh: Record<string, string> = {}
  for (const field of template.value?.merge_fields ?? []) fresh[field] = values.value[field] ?? ''
  if ('tarih' in fresh && !fresh.tarih) fresh.tarih = new Date().toLocaleDateString('tr-TR')
  values.value = fresh
  if (!title.value && template.value) title.value = template.value.title
})

// Choosing a matter fills in what is already known about the case, without
// overwriting anything the user has typed.
watch(matterId, async (id) => {
  const matter = matters.value.find((m) => m.id === id)
  if (!matter) return
  if (!title.value || title.value === template.value?.title) {
    title.value = `${matter.title} — ${template.value?.title ?? 'Dilekçe'}`
  }
  if (!matter.case_file) return
  try {
    const { data: caseFile } = await client.get<CaseFile>(`/uyap/case-files/${matter.case_file}/`)
    const party = (role: string) => caseFile.taraflar.filter((t) => t.rol.toLowerCase().startsWith(role)).map((t) => t.ad).join(', ')
    const known: Record<string, string> = {
      mahkeme_adi: caseFile.mahkeme.toLocaleUpperCase('tr-TR'), davaci_adi: party('davacı'), davali_adi: party('davalı'),
    }
    for (const [field, value] of Object.entries(known)) {
      if (field in values.value && !values.value[field] && value) values.value[field] = value
    }
  } catch {
    // The matter's UYAP details are a convenience; the form works without them.
  }
})

async function create() {
  if (!title.value.trim()) return
  creating.value = true
  error.value = ''
  try {
    const draft = await practiceApi.createDraft({
      title: title.value.trim(), template: templateKey.value || null, matter: matterId.value || null, values: values.value,
    })
    router.push({ name: 'draft-editor', params: { id: draft.id } })
  } catch {
    error.value = 'Taslak oluşturulamadı.'
  } finally {
    creating.value = false
  }
}

async function remove(draft: Draft) {
  if (!window.confirm(`"${draft.title}" taslağı silinsin mi?`)) return
  await practiceApi.deleteDraft(draft.id)
  drafts.value = drafts.value.filter((d) => d.id !== draft.id)
}

onMounted(load)
</script>

<template>
  <div class="mx-auto max-w-3xl px-4 py-8 sm:px-6">
    <h1 class="mb-1 text-2xl font-semibold">Dilekçeler</h1>
    <p class="mb-6 text-sm" style="color: var(--color-text-muted)">
      Bir şablondan başlayın, dosyanızdaki bilgilerle doldurun, emsal kararlarla destekleyin ve Word ya da UDF olarak
      indirin. Burada hazırlanan her metin bir taslaktır; göndermeden önce mutlaka gözden geçirin.
    </p>

    <form
      class="mb-8 space-y-3 rounded-xl border p-4"
      style="border-color: var(--color-border); background: var(--color-surface)"
      @submit.prevent="create"
    >
      <h2 class="text-sm font-semibold">Yeni dilekçe</h2>
      <div class="flex flex-wrap gap-3">
        <div class="min-w-0 flex-1" style="min-width: 200px">
          <label for="draft-template" class="mb-1 block text-xs font-medium">Şablon</label>
          <select
            id="draft-template" v-model="templateKey"
            class="w-full rounded-lg border px-3 py-2 text-sm"
            style="border-color: var(--color-border); background: var(--color-bg)"
          >
            <option value="">Boş taslak</option>
            <option v-for="t in templates" :key="t.key" :value="t.key">{{ t.title }}</option>
          </select>
        </div>
        <div class="min-w-0 flex-1" style="min-width: 200px">
          <label for="draft-matter" class="mb-1 block text-xs font-medium">Dosya (opsiyonel)</label>
          <select
            id="draft-matter" v-model="matterId"
            class="w-full rounded-lg border px-3 py-2 text-sm"
            style="border-color: var(--color-border); background: var(--color-bg)"
          >
            <option value="">—</option>
            <option v-for="m in matters" :key="m.id" :value="m.id">{{ m.title }}</option>
          </select>
        </div>
      </div>
      <div>
        <label for="draft-title" class="mb-1 block text-xs font-medium">Taslağın adı</label>
        <input
          id="draft-title" v-model="title" required
          class="w-full rounded-lg border px-3 py-2 text-sm"
          style="border-color: var(--color-border); background: var(--color-bg)"
        />
      </div>

      <template v-if="template">
        <p class="text-xs" style="color: var(--color-text-muted)">
          Boş bıraktığınız alanlar taslakta <code>[alan_adı]</code> olarak görünür; sonradan metinde doldurabilirsiniz.
        </p>
        <div v-for="field in template.merge_fields" :key="field">
          <label :for="`field-${field}`" class="mb-1 block text-xs font-medium">{{ FIELD_LABELS[field] ?? field }}</label>
          <textarea
            v-if="LONG_FIELDS.has(field)" :id="`field-${field}`" v-model="values[field]" rows="3"
            class="w-full rounded-lg border px-3 py-2 text-sm"
            style="border-color: var(--color-border); background: var(--color-bg)"
          />
          <input
            v-else :id="`field-${field}`" v-model="values[field]"
            class="w-full rounded-lg border px-3 py-2 text-sm"
            style="border-color: var(--color-border); background: var(--color-bg)"
          />
        </div>
      </template>

      <button
        type="submit" :disabled="creating"
        class="rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60"
        style="background: var(--color-primary); color: var(--color-primary-contrast)"
      >
        Taslağı oluştur
      </button>
      <p v-if="error" class="text-sm" style="color: var(--color-danger)" role="alert">{{ error }}</p>
    </form>

    <h2 class="mb-2 text-sm font-semibold">Taslaklarım</h2>
    <div v-if="loading" class="py-10 text-center" style="color: var(--color-text-muted)">Yükleniyor…</div>
    <p v-else-if="drafts.length === 0" class="text-sm" style="color: var(--color-text-muted)">Henüz taslak yok.</p>
    <ul v-else class="space-y-2">
      <li
        v-for="d in drafts" :key="d.id"
        class="flex items-center justify-between gap-3 rounded-xl border p-3 text-sm"
        style="border-color: var(--color-border); background: var(--color-surface)"
      >
        <div class="min-w-0">
          <router-link :to="{ name: 'draft-editor', params: { id: d.id } }" class="font-medium hover:underline">
            {{ d.title }}
          </router-link>
          <p class="text-xs" style="color: var(--color-text-muted)">
            Son değişiklik: {{ new Date(d.updated_at).toLocaleString('tr-TR') }}
          </p>
        </div>
        <button class="shrink-0 text-xs" style="color: var(--color-danger)" @click="remove(d)">Sil</button>
      </li>
    </ul>
  </div>
</template>
