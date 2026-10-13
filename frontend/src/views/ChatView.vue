<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import * as chatApi from '@/api/chat'
import type { RetrievalStage } from '@/api/chat'
import type { ChatMessage, ChatSession, Citation } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import CitationChip from '@/components/CitationChip.vue'
import SearchProgressSteps from '@/components/SearchProgressSteps.vue'

const props = defineProps<{ id?: string }>()
const router = useRouter()
const auth = useAuthStore()

const sessions = ref<ChatSession[]>([])
const messages = ref<ChatMessage[]>([])
const scopeDocumentId = ref<string | null>(null)
const scopeMatterId = ref<string | null>(null)
const question = ref('')
const loadingSession = ref(false)
const mode = ref<'plain' | 'professional'>(auth.user?.default_response_mode ?? 'plain')
const messagesEnd = ref<HTMLElement | null>(null)

// 'idle' | 'retrieving' (RAG lookup in progress, no tokens yet) | 'streaming' (tokens arriving)
const phase = ref<'idle' | 'retrieving' | 'streaming'>('idle')
// Scoped chat (pinned to one document/matter) skips retrieval and reports
// a single 'db' stage — this stays null in that case since there's nothing
// meaningful to show a 3-step box for.
const retrievalStage = ref<RetrievalStage | null>(null)

async function loadSessions() {
  sessions.value = await chatApi.listSessions()
}

async function loadSession(id: string) {
  loadingSession.value = true
  try {
    const detail = await chatApi.getSession(id)
    messages.value = detail.messages
    scopeDocumentId.value = detail.scope_document
    scopeMatterId.value = detail.scope_matter
  } finally {
    loadingSession.value = false
    scrollToBottom()
  }
}

function scrollToBottom() {
  nextTick(() => messagesEnd.value?.scrollIntoView({ behavior: 'smooth' }))
}

function newChat() {
  router.push({ name: 'chat', params: {} })
  messages.value = []
  scopeDocumentId.value = null
  scopeMatterId.value = null
}

function tempId(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

async function send() {
  const text = question.value.trim()
  if (!text || phase.value !== 'idle') return
  question.value = ''

  let sessionId = props.id
  if (!sessionId) {
    const session = await chatApi.createSession()
    sessionId = session.id
    sessions.value.unshift(session)
    router.replace({ name: 'chat', params: { id: sessionId } })
  }

  messages.value.push({
    id: tempId('user'),
    role: 'user',
    content: text,
    citations: [],
    created_at: new Date().toISOString(),
  })
  phase.value = 'retrieving'
  retrievalStage.value = null
  scrollToBottom()

  let assistantIndex = -1

  await chatApi.streamAsk(sessionId, text, mode.value, {
    onRetrieving(stage) {
      phase.value = 'retrieving'
      if (stage) retrievalStage.value = stage
    },
    onSources(citations: Citation[]) {
      phase.value = 'streaming'
      retrievalStage.value = null
      messages.value.push({
        id: tempId('assistant'),
        role: 'assistant',
        content: '',
        citations,
        created_at: new Date().toISOString(),
      })
      assistantIndex = messages.value.length - 1
      scrollToBottom()
    },
    onToken(chunk: string) {
      if (assistantIndex === -1) return
      messages.value[assistantIndex].content += chunk
      scrollToBottom()
    },
    onDone(fullText: string, citations: Citation[]) {
      if (assistantIndex !== -1) {
        messages.value[assistantIndex].content = fullText
        messages.value[assistantIndex].citations = citations
      }
      phase.value = 'idle'
      const idx = sessions.value.findIndex((s) => s.id === sessionId)
      if (idx !== -1 && !sessions.value[idx].title) sessions.value[idx].title = text.slice(0, 60)
      scrollToBottom()
    },
    onError(message: string) {
      if (assistantIndex === -1) {
        messages.value.push({ id: tempId('assistant'), role: 'assistant', content: '', citations: [], created_at: new Date().toISOString() })
        assistantIndex = messages.value.length - 1
      }
      messages.value[assistantIndex].content = `⚠️ ${message}`
      phase.value = 'idle'
      scrollToBottom()
    },
  })

  phase.value = 'idle'
}

const emptyState = computed(() => !loadingSession.value && messages.value.length === 0)

onMounted(() => {
  loadSessions()
  if (props.id) loadSession(props.id)
})

watch(
  () => props.id,
  (id) => {
    if (id) loadSession(id)
    else {
      messages.value = []
      scopeDocumentId.value = null
      scopeMatterId.value = null
    }
  },
)
</script>

<template>
  <div class="flex h-full">
    <!-- Session history -->
    <aside
      class="hidden w-64 shrink-0 flex-col overflow-y-auto border-r p-3 sm:flex"
      style="border-color: var(--color-border)"
    >
      <button
        class="mb-3 rounded-lg border px-3 py-2 text-left text-sm font-medium"
        style="border-color: var(--color-border)"
        @click="newChat"
      >
        + Yeni sohbet
      </button>
      <router-link
        v-for="s in sessions"
        :key="s.id"
        :to="{ name: 'chat', params: { id: s.id } }"
        class="mb-1 truncate rounded-lg px-3 py-2 text-sm"
        :style="
          s.id === props.id
            ? 'background: var(--color-bg); font-weight: 500;'
            : 'color: var(--color-text-muted)'
        "
      >
        {{ s.title || 'Yeni sohbet' }}
      </router-link>
    </aside>

    <!-- Conversation -->
    <div class="flex min-w-0 flex-1 flex-col">
      <div class="flex items-center justify-between border-b px-6 py-3" style="border-color: var(--color-border)">
        <div>
          <h1 class="text-base font-semibold">AI Sohbet</h1>
          <p v-if="scopeDocumentId" class="text-xs" style="color: var(--color-text-muted)">
            Bu sohbet seçili karar/mevzuat belgesine odaklanmıştır.
          </p>
          <p v-else-if="scopeMatterId" class="text-xs" style="color: var(--color-text-muted)">
            Bu sohbet bu dosyanın senkronize evrakına odaklanmıştır.
          </p>
        </div>
        <select
          v-model="mode"
          class="rounded-lg border px-2 py-1 text-xs"
          style="border-color: var(--color-border); background: var(--color-surface)"
        >
          <option value="plain">Sade dil</option>
          <option value="professional">Hukukçu modu</option>
        </select>
      </div>

      <div class="flex-1 overflow-y-auto px-6 py-4">
        <div v-if="emptyState" class="mx-auto max-w-lg py-16 text-center" style="color: var(--color-text-muted)">
          <p class="mb-2 text-lg">👋 Merhaba, {{ auth.user?.first_name || auth.user?.username }}</p>
          <p class="text-sm">
            Yargıtay, Danıştay, Anayasa Mahkemesi kararları ve mevzuat hakkında doğal dilde soru sorun.
            Her cevap, dayandığı kaynaklarla birlikte gelir.
          </p>
        </div>

        <div v-for="msg in messages" :key="msg.id" class="mb-5">
          <div
            v-if="msg.role === 'user'"
            class="ml-auto max-w-lg rounded-2xl rounded-br-sm px-4 py-2.5 text-sm"
            style="background: var(--color-primary); color: var(--color-primary-contrast); width: fit-content"
          >
            {{ msg.content }}
          </div>
          <div v-else class="max-w-2xl">
            <div
              class="rounded-2xl rounded-bl-sm border px-4 py-3 text-sm leading-relaxed whitespace-pre-line"
              style="border-color: var(--color-border); background: var(--color-surface)"
            >
              {{ msg.content }}<span v-if="phase === 'streaming' && msg === messages[messages.length - 1]" class="cursor-blink">▍</span>
            </div>
            <div v-if="msg.citations?.length" class="mt-2 space-y-1.5">
              <p class="text-xs font-medium" style="color: var(--color-text-muted)">Kaynaklar:</p>
              <CitationChip v-for="c in msg.citations" :key="c.index" :citation="c" />
            </div>
          </div>
        </div>

        <!-- Retrieval-loading state: shown after the user's question, before
             any tokens (or even the source list) have arrived. Scoped chat
             (pinned document/matter) reports a single 'db' stage with
             nothing to progress through, so it keeps the simple dots;
             general chat shows the real 3-step pipeline (product.md §14). -->
        <div v-if="phase === 'retrieving'" class="max-w-2xl">
          <SearchProgressSteps v-if="retrievalStage" :active-stage="retrievalStage" />
          <div
            v-else
            class="flex items-center gap-2 rounded-2xl rounded-bl-sm border px-4 py-3 text-sm"
            style="border-color: var(--color-border); background: var(--color-surface); color: var(--color-text-muted)"
          >
            <span class="loading-dots"><span></span><span></span><span></span></span>
            İlgili karar ve mevzuatlar aranıyor…
          </div>
        </div>

        <div ref="messagesEnd" />
      </div>

      <div class="border-t p-4" style="border-color: var(--color-border)">
        <form class="flex gap-2" @submit.prevent="send">
          <input
            v-model="question"
            type="text"
            placeholder="Sorunuzu yazın… (örn. Kiracı kira bedelini ödemezse ne olur?)"
            :disabled="phase !== 'idle'"
            class="flex-1 rounded-lg border px-4 py-2.5 text-sm outline-none focus:ring-2"
            style="border-color: var(--color-border); background: var(--color-surface)"
          />
          <button
            type="submit"
            :disabled="phase !== 'idle' || !question.trim()"
            class="rounded-lg px-5 py-2.5 text-sm font-medium disabled:opacity-60"
            style="background: var(--color-primary); color: var(--color-primary-contrast)"
          >
            {{ phase === 'idle' ? 'Gönder' : '…' }}
          </button>
        </form>
        <p class="mt-2 text-xs" style="color: var(--color-text-muted)">
          Bu asistan hukuki tavsiye vermez; yalnızca kaynaklara dayalı araştırma yardımı sağlar. Nihai
          değerlendirme size aittir.
        </p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cursor-blink {
  animation: blink 1s step-start infinite;
  color: var(--color-primary);
}

@keyframes blink {
  50% {
    opacity: 0;
  }
}

.loading-dots {
  display: inline-flex;
  gap: 3px;
}

.loading-dots span {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--color-text-muted);
  animation: pulse 1.2s infinite ease-in-out;
}

.loading-dots span:nth-child(2) {
  animation-delay: 0.15s;
}

.loading-dots span:nth-child(3) {
  animation-delay: 0.3s;
}

@keyframes pulse {
  0%,
  80%,
  100% {
    opacity: 0.25;
    transform: scale(0.8);
  }
  40% {
    opacity: 1;
    transform: scale(1);
  }
}
</style>
