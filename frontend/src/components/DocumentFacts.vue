<script setup lang="ts">
import { computed } from 'vue'

import type { DocumentFacts } from '@/api/types'

// What the document's own text says about it, read by rule when it was
// stored (backend apps/documents/extraction.py), and where the source's
// listing disagreed with that text.
const props = defineProps<{ facts: DocumentFacts; qualityIssues: string[]; docType: string }>()

const OUTCOMES: Record<string, string> = {
  kabul: 'Kabul', 'kısmen kabul': 'Kısmen kabul', ret: 'Ret', bozma: 'Bozma', onama: 'Onama',
  kaldırma: 'Kaldırma', iptal: 'İptal', düşme: 'Düşme', ihlal: 'İhlal', 'kabul edilemez': 'Kabul edilemez',
}

function trDate(iso?: string) {
  if (!iso) return ''
  const [y, m, d] = iso.slice(0, 10).split('-')
  return `${d}.${m}.${y}`
}

const rows = computed(() => {
  const f = props.facts
  const source = f.source ?? {}
  const list: { label: string; value: string; hint?: string }[] = []
  if (props.docType === 'legislation') {
    if (f.law_number) list.push({ label: 'Kanun numarası', value: f.law_number })
    if (f.adopted_on) list.push({ label: 'Kabul tarihi', value: trDate(f.adopted_on) })
    if (f.gazette_date) list.push({ label: 'Resmî Gazete', value: `${trDate(f.gazette_date)} · ${f.gazette_number ?? ''}` })
    return list
  }
  if (source.decision_type) list.push({ label: 'Karar türü', value: source.decision_type })
  if (f.court) list.push({ label: 'Mahkeme', value: f.court })
  if (f.case_type) list.push({ label: 'Dava', value: f.case_type })
  if (f.filing_date) list.push({ label: 'Dava tarihi', value: trDate(f.filing_date) })
  if (source.application_date) list.push({ label: 'Başvuru tarihi', value: trDate(source.application_date) })
  if (source.outcome) list.push({ label: 'Sonuç', value: source.outcome, hint: 'Kaynağın bildirdiği' })
  else if (f.outcome) list.push({ label: 'Sonuç', value: OUTCOMES[f.outcome] ?? f.outcome, hint: 'Hüküm fıkrasından okundu; kontrol edin' })
  if (f.remedy) list.push({ label: 'Kanun yolu', value: f.remedy })
  if (source.gazette_date) list.push({ label: 'Resmî Gazete', value: `${trDate(source.gazette_date)} · ${source.gazette_number ?? ''}` })
  return list
})

const listingDisagreed = computed(() => props.qualityIssues.some((i) => i.startsWith('listing_')) && props.facts.listing)
</script>

<template>
  <section
    v-if="rows.length || facts.cited_laws?.length || facts.cited_articles?.length || listingDisagreed"
    class="mb-6 rounded-xl border p-4 text-sm" style="border-color: var(--color-border); background: var(--color-surface)"
    data-testid="document-facts"
  >
    <h2 class="mb-2 text-sm font-semibold">
      Künye <span class="text-xs font-normal" style="color: var(--color-text-muted)">— metinden okundu</span>
    </h2>

    <p
      v-if="listingDisagreed && facts.listing" class="mb-3 rounded-lg border px-3 py-2 text-xs"
      style="border-color: #a15c00" role="note" data-testid="listing-disagreement"
    >
      ⚠️ Kaynak sitenin listesinde bu belge
      <strong>E.{{ facts.listing.esas_no }} K.{{ facts.listing.karar_no }}</strong>
      <template v-if="facts.listing.decision_date"> ({{ trDate(facts.listing.decision_date) }})</template>
      olarak geçiyor; belgenin kendi metnindeki künye farklı olduğu için metindeki kullanıldı.
    </p>

    <dl class="grid gap-x-4 gap-y-1.5 sm:grid-cols-[max-content_1fr]">
      <template v-for="row in rows" :key="row.label">
        <dt style="color: var(--color-text-muted)">{{ row.label }}</dt>
        <dd>
          {{ row.value }}
          <span v-if="row.hint" class="text-xs" style="color: var(--color-text-muted)">({{ row.hint }})</span>
        </dd>
      </template>
    </dl>

    <div v-if="facts.cited_laws?.length || facts.cited_articles?.length" class="mt-3">
      <p class="mb-1 text-xs font-medium" style="color: var(--color-text-muted)">Metinde geçen mevzuat</p>
      <ul class="flex flex-wrap gap-1.5 text-xs">
        <li
          v-for="law in facts.cited_laws ?? []" :key="law.number"
          class="rounded-full border px-2 py-0.5" style="border-color: var(--color-border)"
        >
          {{ law.number }} sayılı {{ law.name }}
        </li>
        <li
          v-for="ref in facts.cited_articles ?? []" :key="ref"
          class="rounded-full border px-2 py-0.5" style="border-color: var(--color-border)"
        >
          {{ ref }}
        </li>
      </ul>
    </div>
  </section>
</template>
