import client, { baseURL, getAccessToken } from './client'
import type { ChatSession, ChatSessionDetail, Citation } from './types'

export async function listSessions() {
  const res = await client.get<{ results: ChatSession[] } | ChatSession[]>('/chat/sessions/')
  const data = res.data
  return Array.isArray(data) ? data : data.results
}

export async function createSession(scopeDocument?: string, scopeMatter?: string) {
  const res = await client.post<ChatSession>('/chat/sessions/', {
    scope_document: scopeDocument ?? null,
    scope_matter: scopeMatter ?? null,
  })
  return res.data
}

export async function getSession(id: string) {
  const res = await client.get<ChatSessionDetail>(`/chat/sessions/${id}/`)
  return res.data
}

export type RetrievalStage = 'db' | 'live' | 'rerank'

export interface StreamHandlers {
  onRetrieving?: (stage?: RetrievalStage) => void
  onSources?: (citations: Citation[], grounded: boolean) => void
  onToken?: (text: string) => void
  onDone?: (fullText: string, citations: Citation[], grounded: boolean) => void
  onError?: (message: string) => void
}

interface StreamEvent {
  type: 'user_message' | 'retrieving' | 'sources' | 'token' | 'done' | 'error' | 'saved'
  stage?: RetrievalStage
  citations?: Citation[]
  grounded?: boolean
  text?: string
  full_text?: string
  message?: string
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
      handlers.onDone?.(event.full_text ?? '', event.citations ?? [], event.grounded ?? false)
      break
    case 'error':
      handlers.onError?.(event.message ?? 'Bilinmeyen bir hata oluştu.')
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
        dispatch(JSON.parse(line.slice(5).trim()) as StreamEvent, handlers)
      } catch {
        // malformed/partial chunk — skip rather than crash the stream
      }
    }
  }
}
