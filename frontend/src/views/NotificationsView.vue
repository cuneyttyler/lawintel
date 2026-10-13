<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import * as notificationsApi from '@/api/notifications'
import type { AppNotification } from '@/api/notifications'
import { useNotificationStore } from '@/stores/notifications'

const router = useRouter()
const store = useNotificationStore()

const notifications = ref<AppNotification[]>([])
const loading = ref(true)

const KIND_ICONS: Record<AppNotification['kind'], string> = {
  new_document: '📄', hearing: '📅', sync_problem: '⚠️',
}

async function load() {
  loading.value = true
  try {
    const page = await notificationsApi.listNotifications()
    notifications.value = page.results
    store.unread = page.unread
  } finally {
    loading.value = false
  }
}

async function open(notification: AppNotification) {
  if (!notification.read_at) {
    const updated = await notificationsApi.markRead(notification.id)
    notification.read_at = updated.read_at
    store.unread = Math.max(0, store.unread - 1)
  }
  if (notification.link) router.push(notification.link)
}

async function markAllRead() {
  await notificationsApi.markAllRead()
  const now = new Date().toISOString()
  notifications.value.forEach((n) => (n.read_at ??= now))
  store.unread = 0
}

onMounted(load)
</script>

<template>
  <div class="mx-auto max-w-2xl px-4 py-8 sm:px-6">
    <div class="mb-6 flex items-center justify-between">
      <h1 class="text-2xl font-semibold">Bildirimler</h1>
      <button
        v-if="store.unread > 0"
        class="text-sm"
        style="color: var(--color-primary)"
        @click="markAllRead"
      >
        Tümünü okundu say
      </button>
    </div>

    <div v-if="loading" class="py-16 text-center" style="color: var(--color-text-muted)">Yükleniyor…</div>
    <p v-else-if="notifications.length === 0" class="py-16 text-center" style="color: var(--color-text-muted)">
      Bildirim yok. UYAP dosyalarınıza yeni evrak geldiğinde veya bir duruşma tarihi değiştiğinde burada görünür.
    </p>
    <ul v-else class="space-y-2">
      <li v-for="n in notifications" :key="n.id">
        <button
          type="button"
          class="flex w-full items-start gap-3 rounded-xl border p-3 text-left text-sm"
          style="border-color: var(--color-border); background: var(--color-surface)"
          :style="n.read_at ? 'opacity: 0.6' : ''"
          @click="open(n)"
        >
          <span aria-hidden="true">{{ KIND_ICONS[n.kind] }}</span>
          <span class="min-w-0 flex-1">
            <span class="block font-medium">
              {{ n.title }}
              <span v-if="!n.read_at" class="ml-1 text-xs" style="color: var(--color-primary)">● yeni</span>
            </span>
            <span v-if="n.body" class="block whitespace-pre-line text-xs" style="color: var(--color-text-muted)">{{ n.body }}</span>
            <span class="block text-xs" style="color: var(--color-text-muted)">
              {{ new Date(n.created_at).toLocaleString('tr-TR') }}
            </span>
          </span>
        </button>
      </li>
    </ul>
  </div>
</template>
