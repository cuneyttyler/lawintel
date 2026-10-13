import client from './client'
import type {
  Deadline,
  DeadlineRule,
  Folder,
  IcraHarciResult,
  LibraryItem,
  Matter,
  MatterDetail,
  MatterStage,
  NispiVekaletUcretiResult,
  Paginated,
  PetitionTemplate,
  YasalFaizResult,
} from './types'

// --- Matters ---

export async function listMatters() {
  const res = await client.get<Paginated<Matter>>('/practice/matters/')
  return res.data.results
}

export async function getMatter(id: string) {
  const res = await client.get<MatterDetail>(`/practice/matters/${id}/`)
  return res.data
}

export async function createMatter(payload: { title: string; client_name?: string; case_file?: string | null }) {
  const res = await client.post<Matter>('/practice/matters/', payload)
  return res.data
}

export async function updateMatterStage(id: string, stage: MatterStage) {
  const res = await client.patch<Matter>(`/practice/matters/${id}/`, { stage })
  return res.data
}

export async function updateMatter(id: string, payload: Partial<Pick<Matter, 'title' | 'client_name' | 'notes'>>) {
  const res = await client.patch<Matter>(`/practice/matters/${id}/`, payload)
  return res.data
}

/** Folds matter `id` into matter `into` (dosya, tasks, links, chats, notes) and deletes it. */
export async function mergeMatter(id: string, into: string) {
  const res = await client.post<MatterDetail>(`/practice/matters/${id}/merge/`, { into })
  return res.data
}

export async function deleteMatter(id: string) {
  await client.delete(`/practice/matters/${id}/`)
}

export async function linkDocumentToMatter(matterId: string, documentId: string) {
  const res = await client.post(`/practice/matter-links/`, { matter: matterId, document: documentId })
  return res.data
}

// --- Library ---

export async function listFolders() {
  const res = await client.get<Paginated<Folder> | Folder[]>('/practice/folders/')
  const data = res.data
  return Array.isArray(data) ? data : data.results
}

export async function createFolder(name: string, parent?: string | null) {
  const res = await client.post<Folder>('/practice/folders/', { name, parent: parent ?? null })
  return res.data
}

export async function listLibraryItems(folderId?: string) {
  const res = await client.get<Paginated<LibraryItem>>('/practice/library-items/', {
    params: folderId ? { folder: folderId } : {},
  })
  return res.data.results
}

export async function saveToLibrary(documentId: string, opts: { folder?: string | null; note?: string; tags?: string[] } = {}) {
  const res = await client.post<LibraryItem>('/practice/library-items/', {
    document: documentId, folder: opts.folder ?? null, note: opts.note ?? '', tags: opts.tags ?? [],
  })
  return res.data
}

export async function removeFromLibrary(itemId: string) {
  await client.delete(`/practice/library-items/${itemId}/`)
}

// --- Deadlines ---

export async function listDeadlineRules() {
  const res = await client.get<DeadlineRule[]>('/practice/deadline-rules/')
  return res.data
}

export async function listDeadlines(matterId?: string) {
  const res = await client.get<Paginated<Deadline>>('/practice/deadlines/', {
    params: matterId ? { matter: matterId } : {},
  })
  return res.data.results
}

export async function createDeadline(payload: { title: string; due_date: string; matter?: string | null }) {
  const res = await client.post<Deadline>('/practice/deadlines/', payload)
  return res.data
}

export async function createDeadlineFromRule(payload: { rule_key: string; base_date: string; matter?: string | null; title?: string }) {
  const res = await client.post<Deadline>('/practice/deadlines/from-rule/', payload)
  return res.data
}

export async function updateDeadlineStatus(id: string, status: Deadline['status']) {
  const res = await client.patch<Deadline>(`/practice/deadlines/${id}/`, { status })
  return res.data
}

// --- Petition templates ---

export async function listTemplates() {
  const res = await client.get<PetitionTemplate[]>('/practice/templates/')
  return res.data
}

export async function renderTemplate(key: string, values: Record<string, string>) {
  const res = await client.post<{ rendered: string }>(`/practice/templates/${key}/render/`, { values })
  return res.data.rendered
}

// --- Calculators ---

export async function calculateNispiVekaletUcreti(davaDegeri: number) {
  const res = await client.post<NispiVekaletUcretiResult>('/practice/calculators/nispi_vekalet_ucreti/', {
    dava_degeri: davaDegeri,
  })
  return res.data
}

export async function calculateYasalFaiz(principal: number, annualRatePercent: number, startDate: string, endDate: string) {
  const res = await client.post<YasalFaizResult>('/practice/calculators/yasal_faiz/', {
    principal, annual_rate_percent: annualRatePercent, start_date: startDate, end_date: endDate,
  })
  return res.data
}

export async function calculateIcraHarci(tutar: number, ratePercent: number) {
  const res = await client.post<IcraHarciResult>('/practice/calculators/icra_harci/', {
    tutar, rate_percent: ratePercent,
  })
  return res.data
}
