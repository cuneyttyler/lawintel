import client, { baseURL, getAccessToken } from './client'
import type { DocumentDetail, DocumentListItem, Paginated } from './types'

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
}

export async function searchDocuments(params: SearchParams) {
  const res = await client.get<Paginated<DocumentListItem>>('/documents/', { params })
  return res.data
}

export type SearchStage = 'db' | 'live' | 'rerank'

export interface SearchStreamHandlers {
  onProgress?: (stage: SearchStage) => void
  onResults?: (results: DocumentListItem[], count: number, fallback: boolean, deepSearch: boolean) => void
  onError?: (message: string) => void
}

interface SearchStreamEvent {
  type: 'progress' | 'results'
  stage?: SearchStage
  results?: DocumentListItem[]
  count?: number
  fallback?: boolean
  deep_search?: boolean
}

/** Streams search progress over SSE — same real 3-step pipeline
 * (db -> live -> rerank) as the plain searchDocuments() call, just with
 * progress events surfaced as they happen instead of one opaque wait
 * (product.md §14: a progress box reflecting real backend state, not a
 * fake timer). Same fetch+ReadableStream approach as streamAsk in chat.ts,
 * for the same reason: EventSource can't send an Authorization header. */
export async function streamSearch(params: SearchParams, handlers: SearchStreamHandlers): Promise<void> {
  const token = getAccessToken()
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') query.set(key, String(value))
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

  if (!res.ok || !res.body) {
    handlers.onError?.('Sunucuya bağlanılamadı.')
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
          handlers.onResults?.(event.results ?? [], event.count ?? 0, event.fallback ?? false, event.deep_search ?? false)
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

export async function listChambers(source?: string) {
  const res = await client.get<{ chambers: string[] }>('/documents/chambers/', { params: { source } })
  return res.data.chambers
}

export async function listNormTypes() {
  const res = await client.get<{ norm_types: string[] }>('/documents/norm-types/')
  return res.data.norm_types
}
