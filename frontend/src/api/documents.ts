import client, { baseURL, getAccessToken } from './client'
import type { DocumentDetail, DocumentListItem, DocumentSummary, Paginated, DocumentReference } from './types'

export interface SearchParams {
  q?: string
  country?: string
  source?: string
  doc_type?: string
  chamber?: string
  norm_type?: string
  date_from?: string
  date_to?: string
  esas_no?: string
  karar_no?: string
  sort?: 'relevance' | 'newest'
  /** Also search the government sites, even if our own index has matches. */
  live?: boolean
  page?: number
}

export async function searchDocuments(params: SearchParams) {
  const res = await client.get<Paginated<DocumentListItem>>('/documents/', { params })
  return res.data
}

export type SearchStage = 'db' | 'live'

/** What kind of answer a result set is — see DocumentSearchView in the backend. */
export interface SearchOutcome {
  results: DocumentListItem[]
  /** Size of the whole result set, across all pages. */
  count: number
  page: number
  numPages: number
  /** No document contains every search term; the closest matches are shown. */
  fallback: boolean
  /** The government sites were searched for this request. */
  liveSearch: boolean
  /** How many documents fetched from those sites match the query and are in the results. */
  liveAdded: number
  /** Embedding similarity contributed to the ranking. */
  semantic: boolean
  /** More documents match than the result set holds. */
  moreAvailable: boolean
}

export interface SearchStreamHandlers {
  onProgress?: (stage: SearchStage) => void
  onResults?: (outcome: SearchOutcome) => void
  /** `subscribe`: the free allowance is used up; the way on is a subscription. */
  onError?: (message: string, info?: { subscribe?: boolean }) => void
}

interface SearchStreamEvent {
  type: 'progress' | 'results'
  stage?: SearchStage
  results?: DocumentListItem[]
  count?: number
  page?: number
  num_pages?: number
  fallback?: boolean
  live_search?: boolean
  live_added?: number
  semantic?: boolean
  more_available?: boolean
}

/** Runs a search over SSE. The search is answered from our own index; a
 * `live` progress event arrives only if the backend goes on to search the
 * government sites (nothing found locally, or `live: true` was asked for),
 * which is the one slow step worth showing progress for. fetch +
 * ReadableStream, not EventSource, for the same reason as streamAsk in
 * chat.ts: EventSource can't send an Authorization header. */
export async function streamSearch(params: SearchParams, handlers: SearchStreamHandlers): Promise<void> {
  const token = getAccessToken()
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '' && value !== false) query.set(key, String(value))
  }

  let res: Response
  try {
    res = await fetch(`${baseURL}/documents/search-stream/?${query.toString()}`, {
      headers: {
        'bypass-tunnel-reminder': 'true',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    })
  } catch {
    handlers.onError?.('Sunucuya bağlanılamadı.')
    return
  }

  if (res.status === 402) {
    let detail = 'Ücretsiz arama hakkınız doldu. Sınırsız arama için abone olun.'
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      // not JSON: keep the default text
    }
    handlers.onError?.(detail, { subscribe: true })
    return
  }
  if (!res.ok || !res.body) {
    handlers.onError?.(res.status === 401 ? 'Oturumunuz sona erdi. Lütfen yeniden giriş yapın.' : 'Arama yapılamadı.')
    return
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const chunks = buffer.split('\n\n')
    buffer = chunks.pop() ?? ''
    for (const chunk of chunks) {
      const line = chunk.trim()
      if (!line.startsWith('data:')) continue
      try {
        const event = JSON.parse(line.slice(5).trim()) as SearchStreamEvent
        if (event.type === 'progress' && event.stage) {
          handlers.onProgress?.(event.stage)
        } else if (event.type === 'results') {
          handlers.onResults?.({
            results: event.results ?? [],
            count: event.count ?? 0,
            page: event.page ?? 1,
            numPages: event.num_pages ?? 1,
            fallback: event.fallback ?? false,
            liveSearch: event.live_search ?? false,
            liveAdded: event.live_added ?? 0,
            semantic: event.semantic ?? false,
            moreAvailable: event.more_available ?? false,
          })
        }
      } catch {
        // malformed/partial chunk — skip rather than crash the stream
      }
    }
  }
}

export async function getDocument(id: string) {
  const res = await client.get<DocumentDetail>(`/documents/${id}/`)
  return res.data
}

/** The document's AI summary, generated now if it has none yet. */
export async function summarizeDocument(id: string) {
  const res = await client.post<DocumentSummary>(`/documents/${id}/summary/`)
  return res.data
}

/** Documents close in meaning to this one. `available` is false while it has no embedding. */
export async function listSimilarDocuments(id: string) {
  const res = await client.get<{ available: boolean; results: DocumentListItem[] }>(`/documents/${id}/similar/`)
  return res.data
}

/** LLM tarafından çıkarılmış, metinde geçen atıfların listesi (önceki sayfada cache'li). */
export async function getDocumentReferences(id: string, chunk = 0) {
  const res = await client.get<{ references: DocumentReference[]; chunk: number; total_chunks: number }>(
    `/documents/${id}/references/`,
    { params: { chunk } },
  )
  return res.data
}

export async function listChambers(source?: string) {
  const res = await client.get<{ chambers: string[] }>('/documents/chambers/', { params: { source } })
  return res.data.chambers
}

export async function listNormTypes() {
  const res = await client.get<{ norm_types: string[] }>('/documents/norm-types/')
  return res.data.norm_types
}
