import client, { baseURL, getAccessToken } from './client'
import type { ChatSession, ChatSessionDetail, Citation, Verification } from './types'

export async function listSessions() {
  const res = await client.get<{ results: ChatSession[] } | ChatSession[]>('/chat/sessions/')
  const data = res.data
  return Array.isArray(data) ? data : data.results
}

export async function createSession(scopeDocument?: string, scopeMatter?: string, scopeUpload?: string) {
  const res = await client.post<ChatSession>('/chat/sessions/', {
    scope_document: scopeDocument ?? null,
    scope_matter: scopeMatter ?? null,
    scope_upload: scopeUpload ?? null,
  })
  return res.data
}

export async function getSession(id: string) {
  const res = await client.get<ChatSessionDetail>(`/chat/sessions/${id}/`)
  return res.data
}

export async function renameSession(id: string, title: string) {
  const res = await client.patch<ChatSession>(`/chat/sessions/${id}/`, { title })
  return res.data
}

export async function deleteSession(id: string) {
  await client.delete(`/chat/sessions/${id}/`)
}

export async function reportAnswer(messageId: string, note: string) {
  await client.post(`/chat/messages/${messageId}/report/`, { note })
}

export type RetrievalStage = 'db' | 'live'

export interface StreamHandlers {
  onRetrieving?: (stage?: RetrievalStage) => void
  onSources?: (citations: Citation[], grounded: boolean) => void
  onToken?: (text: string) => void
  onDone?: (answer: { fullText: string; citations: Citation[]; grounded: boolean; verification: Verification }) => void
  onError?: (message: string) => void
  /** The assistant's message was stored; `incomplete` if it stopped early. */
  onSaved?: (id: string, incomplete: boolean) => void
}

interface StreamEvent {
  type: 'user_message' | 'retrieving' | 'sources' | 'token' | 'done' | 'error' | 'saved'
  stage?: RetrievalStage
  citations?: Citation[]
  grounded?: boolean
  text?: string
  full_text?: string
  message?: string
  verification?: Verification
  id?: string
  incomplete?: boolean
}

function dispatch(event: StreamEvent, handlers: StreamHandlers) {
  switch (event.type) {
    case 'retrieving':
      handlers.onRetrieving?.(event.stage)
      break
    case 'sources':
      handlers.onSources?.(event.citations ?? [], event.grounded ?? false)
      break
    case 'token':
      if (event.text) handlers.onToken?.(event.text)
      break
    case 'done':
      handlers.onDone?.({
        fullText: event.full_text ?? '',
        citations: event.citations ?? [],
        grounded: event.grounded ?? false,
        verification: event.verification ?? {},
      })
      break
    case 'error':
      handlers.onError?.(event.message ?? 'Bilinmeyen bir hata oluştu.')
      break
    case 'saved':
      if (event.id) handlers.onSaved?.(event.id, event.incomplete ?? false)
      break
  }
}

/** Streams an answer over SSE: retrieving -> sources -> token* -> done.
 * Uses fetch + ReadableStream rather than EventSource because EventSource
 * can't send an Authorization header. */
export async function streamAsk(
  sessionId: string,
  question: string,
  mode: 'plain' | 'professional' | undefined,
  handlers: StreamHandlers,
): Promise<void> {
  const token = getAccessToken()
  let res: Response
  try {
    res = await fetch(`${baseURL}/chat/sessions/${sessionId}/ask_stream/`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'bypass-tunnel-reminder': 'true', // see client.ts's TUNNEL_BYPASS_HEADERS comment
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ question, mode }),
    })
  } catch {
    handlers.onError?.('Sunucuya bağlanılamadı.')
    return
  }

  if (!res.ok || !res.body) {
    // A refusal the server explains (allowance used up, too many requests,
    // unverified address) is shown in its own words.
    let message = 'Sunucuya bağlanılamadı.'
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') message = body.detail
    } catch {
      // not JSON: keep the generic message
    }
    handlers.onError?.(message)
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
        dispatch(JSON.parse(line.slice(5).trim()) as StreamEvent, handlers)
      } catch {
        // malformed/partial chunk — skip rather than crash the stream
      }
    }
  }
}
