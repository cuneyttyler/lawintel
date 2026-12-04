<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import * as chatApi from '@/api/chat'
import type { RetrievalStage } from '@/api/chat'
import type { ChatMessage, ChatSession, Citation } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import CitationChip from '@/components/CitationChip.vue'
import MessageBody from '@/components/MessageBody.vue'
import ReportCitation from '@/components/ReportCitation.vue'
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

// 'idle' | 'retrieving' (looking for sources, no tokens yet) | 'streaming' (tokens arriving)
const phase = ref<'idle' | 'retrieving' | 'streaming'>('idle')
const retrievalStage = ref<RetrievalStage | null>(null)

// The citation marker last clicked: which message it was in and what it points at.
const focused = ref<{ messageId: string; label: string } | null>(null)

// On a phone the session list is hidden until asked for.
const showSessions = ref(false)

// Session being renamed in the sidebar, and its draft title.
const renamingId = ref<string | null>(null)
const renameDraft = ref('')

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
  } catch {
    // Deleted, or not this user's: fall back to an empty new chat.
    router.replace({ name: 'chat', params: {} })
  } finally {
    loadingSession.value = false
    scrollToBottom()
  }
}

function scrollToBottom() {
  nextTick(() => messagesEnd.value?.scrollIntoView({ behavior: 'smooth' }))
}

function clearConversation() {
  messages.value = []
  scopeDocumentId.value = null
  scopeMatterId.value = null
  focused.value = null
}

function newChat() {
  router.push({ name: 'chat', params: {} })
  clearConversation()
}

function tempId(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

/** A message the server has stored has a UUID; one still being written has a temporary id. */
function isStored(message: ChatMessage) {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-/.test(message.id)
}

function emptyAssistant(citations: Citation[] = []): ChatMessage {
  return { id: tempId('assistant'), role: 'assistant', content: '', citations, created_at: new Date().toISOString() }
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
    id: tempId('user'), role: 'user', content: text, citations: [], created_at: new Date().toISOString(),
  })
  phase.value = 'retrieving'
  retrievalStage.value = null
  scrollToBottom()

  // Index of the assistant message this request is filling in.
  let at = -1
  const current = () => messages.value[at]

  await chatApi.streamAsk(sessionId, text, mode.value, {
    onRetrieving(stage) {
      phase.value = 'retrieving'
      if (stage) retrievalStage.value = stage
    },
    onSources(citations) {
      phase.value = 'streaming'
      retrievalStage.value = null
      messages.value.push(emptyAssistant(citations))
      at = messages.value.length - 1
      scrollToBottom()
    },
    onToken(chunk) {
      if (at === -1) return
      current().content += chunk
      scrollToBottom()
    },
    onDone({ fullText, citations, verification }) {
      if (at !== -1) {
        current().content = fullText
        current().citations = citations
        current().verification = verification
      }
      phase.value = 'idle'
      const session = sessions.value.find((s) => s.id === sessionId)
      if (session && !session.title) session.title = text.slice(0, 60)
      scrollToBottom()
    },
    onError(message) {
      // Keep whatever text had arrived; the failure is shown beneath it.
      if (at === -1) {
        messages.value.push(emptyAssistant())
        at = messages.value.length - 1
      }
      current().incomplete = true
      current().error = message
      phase.value = 'idle'
      scrollToBottom()
    },
    onSaved(id, incomplete) {
      if (at === -1) return
      current().id = id
      current().incomplete = incomplete
    },
  })

  phase.value = 'idle'
}

function onCite(message: ChatMessage, label: string) {
  focused.value = { messageId: message.id, label }
}

/** What to tell a source chip: the clicked label if the click was in this message and points into this source. */
function focusFor(message: ChatMessage, citation: Citation): string | null {
  const f = focused.value
  if (!f || f.messageId !== message.id) return null
  return Number(f.label.split('.')[0]) === citation.index ? f.label : null
}

function startRename(session: ChatSession) {
  renamingId.value = session.id
  renameDraft.value = session.title
}

async function commitRename(session: ChatSession) {
  const title = renameDraft.value.trim()
  renamingId.value = null
  if (!title || title === session.title) return
  const updated = await chatApi.renameSession(session.id, title)
  session.title = updated.title
}

async function removeSession(session: ChatSession) {
  if (!window.confirm(`"${session.title || 'Yeni sohbet'}" sohbeti silinsin mi? Bu işlem geri alınamaz.`)) return
  await chatApi.deleteSession(session.id)
  sessions.value = sessions.value.filter((s) => s.id !== session.id)
  if (session.id === props.id) newChat()
}

const emptyState = computed(() => !loadingSession.value && messages.value.length === 0)

onMounted(() => {
  loadSessions()
  if (props.id) loadSession(props.id)
})

watch(
  () => props.id,
  (id) => {
    focused.value = null
    showSessions.value = false
    if (id) {
      // `send` creates the session and navigates to it mid-request; the
      // conversation on screen is already the right one, so don't reload
      // it out from under the streaming answer.
      if (phase.value === 'idle') loadSession(id)
    } else {
      clearConversation()
    }
  },
)
</script>

<template>
  <div class="flex h-full">
    <!-- Session history -->
    <aside
      class="w-64 shrink-0 flex-col overflow-y-auto border-r p-3 sm:flex"
      :class="showSessions ? 'fixed inset-y-0 left-0 z-20 flex' : 'hidden'"
      style="border-color: var(--color-border); background: var(--color-surface)"
    >
      <button
        type="button" class="mb-2 self-end text-sm sm:hidden" aria-label="Sohbet listesini kapat"
        @click="showSessions = false"
      >
        ✕ Kapat
      </button>
      <button
        class="mb-3 rounded-lg border px-3 py-2 text-left text-sm font-medium"
        style="border-color: var(--color-border)"
        @click="newChat"
      >
        + Yeni sohbet
      </button>
      <div
        v-for="s in sessions"
        :key="s.id"
        class="group mb-1 flex items-center gap-1 rounded-lg text-sm"
        :style="s.id === props.id ? 'background: var(--color-bg); font-weight: 500;' : 'color: var(--color-text-muted)'"
      >
        <input
          v-if="renamingId === s.id"
          v-model="renameDraft"
          class="min-w-0 flex-1 rounded border px-2 py-1.5 text-sm"
          style="border-color: var(--color-border); background: var(--color-surface); color: var(--color-text)"
          aria-label="Sohbet adı"
          @keyup.enter="commitRename(s)"
          @keyup.esc="renamingId = null"
          @blur="commitRename(s)"
        />
        <template v-else>
          <router-link :to="{ name: 'chat', params: { id: s.id } }" class="min-w-0 flex-1 truncate px-3 py-2">
            {{ s.title || 'Yeni sohbet' }}
          </router-link>
          <button
            type="button"
            class="shrink-0 px-1 text-xs opacity-0 focus:opacity-100 group-hover:opacity-100"
            :aria-label="`${s.title || 'Yeni sohbet'} sohbetini yeniden adlandır`"
            title="Yeniden adlandır"
            @click="startRename(s)"
          >
            ✎
          </button>
          <button
            type="button"
            class="shrink-0 pr-2 text-xs opacity-0 focus:opacity-100 group-hover:opacity-100"
            style="color: var(--color-danger)"
            :aria-label="`${s.title || 'Yeni sohbet'} sohbetini sil`"
            title="Sil"
            @click="removeSession(s)"
          >
            ✕
          </button>
        </template>
      </div>
    </aside>

    <!-- Conversation -->
    <div class="flex min-w-0 flex-1 flex-col">
      <div class="flex items-center justify-between border-b px-6 py-3" style="border-color: var(--color-border)">
        <div>
          <button
            type="button" class="mb-1 text-xs underline sm:hidden" style="color: var(--color-primary)"
            :aria-expanded="showSessions" @click="showSessions = true"
          >
            Sohbetlerim
          </button>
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
          aria-label="Yanıt modu"
        >
          <option value="plain">Sade dil</option>
          <option value="professional">Hukukçu modu</option>
        </select>
      </div>

      <div class="flex-1 overflow-y-auto px-4 py-4 sm:px-6">
        <div v-if="emptyState" class="mx-auto max-w-lg py-16 text-center" style="color: var(--color-text-muted)">
          <p class="mb-2 text-lg">👋 Merhaba, {{ auth.user?.first_name || auth.user?.username }}</p>
          <p class="text-sm">
            Yargıtay, Danıştay, bölge adliye mahkemeleri ve Anayasa Mahkemesi kararları ile mevzuat hakkında doğal
            dilde soru sorun. Her cevap, dayandığı kaynaklarla birlikte gelir; önceki sorularınızın devamını da
            sorabilirsiniz.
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
          <div v-else class="max-w-2xl" data-testid="assistant-message">
            <div
              v-if="msg.content || (phase === 'streaming' && msg === messages[messages.length - 1])"
              class="rounded-2xl rounded-bl-sm border px-4 py-3 text-sm leading-relaxed"
              style="border-color: var(--color-border); background: var(--color-surface)"
            >
              <MessageBody :content="msg.content" :citations="msg.citations ?? []" @cite="onCite(msg, $event)" />
              <span v-if="phase === 'streaming' && msg === messages[messages.length - 1]" class="cursor-blink">▍</span>
            </div>

            <!-- The answer stopped early. Say so, and say why if we know. -->
            <div
              v-if="msg.incomplete || msg.error"
              class="mt-2 rounded-lg border px-3 py-2 text-xs"
              style="border-color: var(--color-danger); color: var(--color-danger)"
              role="alert"
            >
              <strong v-if="msg.content">Bu yanıt yarıda kesildi.</strong>
              {{ msg.error ?? '' }}
              <span v-if="msg.content">Eksik olabilir; soruyu yeniden sorabilirsiniz.</span>
              <router-link
                v-if="msg.error && msg.error.includes('abone olun')"
                to="/fiyatlar" class="ml-1 font-semibold underline" data-testid="chat-subscribe"
              >
                Abone ol
              </router-link>
            </div>

            <!-- References the answer makes that are not in its sources. -->
            <div
              v-if="msg.verification?.status === 'issues'"
              class="mt-2 rounded-lg border px-3 py-2 text-xs"
              style="border-color: #a15c00; background: var(--color-bg)"
              role="alert"
              data-testid="verification-issues"
            >
              <p class="mb-1 font-semibold" style="color: #a15c00">
                ⚠️ Bu yanıttaki bazı atıflar kaynaklarla doğrulanamadı — kullanmadan önce kontrol edin:
              </p>
              <ul class="list-disc pl-4">
                <li v-for="(issue, i) in msg.verification.issues" :key="i">
                  <strong v-if="issue.text">{{ issue.text }}:</strong> {{ issue.detail }}
                </li>
              </ul>
            </div>
            <p
              v-else-if="msg.verification?.status === 'ok'"
              class="mt-2 text-xs"
              style="color: var(--color-text-muted)"
              data-testid="verification-ok"
            >
              ✓ Yanıttaki atıf, karar ve madde numaraları verilen kaynaklarda bulundu. Bu, yanıtın kaynağı doğru
              yorumladığı anlamına gelmez; kaynağı okuyun.
            </p>

            <div v-if="msg.citations?.length" class="mt-2 space-y-1.5">
              <p class="text-xs font-medium" style="color: var(--color-text-muted)">Kaynaklar:</p>
              <CitationChip v-for="c in msg.citations" :key="c.index" :citation="c" :focus="focusFor(msg, c)" />
            </div>

            <!-- Only for a stored answer that made claims from sources. -->
            <ReportCitation v-if="isStored(msg) && msg.verification?.status" :message-id="msg.id" />
          </div>
        </div>

        <!-- Looking for sources: after the question, before any tokens. The
             step box appears only when the live sites are being searched;
             a local lookup is over too quickly to need one. -->
        <div v-if="phase === 'retrieving'" class="max-w-2xl">
          <SearchProgressSteps v-if="retrievalStage === 'live'" :active-stage="retrievalStage" />
          <div
            v-else
            class="flex items-center gap-2 rounded-2xl rounded-bl-sm border px-4 py-3 text-sm"
            style="border-color: var(--color-border); background: var(--color-surface); color: var(--color-text-muted)"
            role="status"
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
            aria-label="Sorunuz"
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
