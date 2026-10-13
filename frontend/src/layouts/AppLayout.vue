<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import { useNotificationStore } from '@/stores/notifications'

const auth = useAuthStore()
const notifications = useNotificationStore()
const router = useRouter()
const route = useRoute()

// On a phone the navigation is a drawer opened from the top bar; from the
// `md` breakpoint up it is the fixed sidebar it has always been.
const drawerOpen = ref(false)
watch(() => route.fullPath, () => (drawerOpen.value = false))

// The unread badge: checked on load and every couple of minutes after, which
// is about how often the extension syncs.
let notificationTimer: ReturnType<typeof setInterval> | null = null
onMounted(() => {
  notifications.refresh()
  notificationTimer = setInterval(notifications.refresh, 120_000)
})
onUnmounted(() => {
  if (notificationTimer) clearInterval(notificationTimer)
})

const initials = computed(() => {
  const u = auth.user
  if (!u) return '?'
  const source = u.first_name || u.username || u.email
  return source.slice(0, 2).toUpperCase()
})

const tierLabel = computed(() => {
  const map: Record<string, string> = { free: 'Ücretsiz', pro: 'Pro', enterprise: 'Kurumsal' }
  return auth.user ? map[auth.user.tier] ?? auth.user.tier : ''
})

function onLogout() {
  auth.logout()
  router.push('/login')
}

const navItems = [
  { name: 'search', to: '/arama', label: 'Karar Arama', icon: '🔍' },
  { name: 'mevzuat-search', to: '/mevzuat', label: 'Mevzuat Arama', icon: '📖' },
  { name: 'chat', to: '/sohbet', label: 'AI Sohbet', icon: '💬' },
  { name: 'matters', to: '/dosyalarim', label: 'Dosyalarım', icon: '🗂️', match: ['matters', 'matter-detail'] },
  { name: 'uploads', to: '/belgelerim', label: 'Belgelerim', icon: '📄', match: ['uploads', 'upload-detail'] },
  { name: 'drafts', to: '/dilekceler', label: 'Dilekçeler', icon: '✍️', match: ['drafts', 'draft-editor'] },
  { name: 'library', to: '/kutuphane', label: 'Kütüphane', icon: '📚' },
  { name: 'tasks', to: '/gorevler', label: 'Görevler', icon: '📅' },
  { name: 'calculators', to: '/hesaplama-araclari', label: 'Hesaplama Araçları', icon: '🧮' },
]

function isActive(item: (typeof navItems)[number], routeName: unknown) {
  return item.match ? item.match.includes(routeName as string) : routeName === item.name
}

const ACTIVE = 'background: var(--color-primary); color: var(--color-primary-contrast)'
const IDLE = 'color: var(--color-text)'
</script>

<template>
  <div class="flex h-screen flex-col md:flex-row" style="background: var(--color-bg)">
    <!-- Top bar: phones only -->
    <header
      class="no-print flex shrink-0 items-center gap-3 border-b px-4 py-3 md:hidden"
      style="background: var(--color-surface); border-color: var(--color-border)"
    >
      <button
        type="button"
        class="rounded-md border px-2.5 py-1 text-lg leading-none"
        style="border-color: var(--color-border)"
        aria-label="Menüyü aç"
        :aria-expanded="drawerOpen"
        aria-controls="app-navigation"
        @click="drawerOpen = true"
      >
        ☰
      </button>
      <span class="font-semibold" style="color: var(--color-primary)">⚖️ Hukuk Asistanı</span>
      <router-link
        v-if="notifications.unread > 0"
        to="/bildirimler"
        class="ml-auto rounded-full px-2 text-xs font-semibold"
        style="background: var(--color-danger); color: white"
      >
        🔔 {{ notifications.unread }}
      </router-link>
    </header>

    <!-- Dimmed backdrop behind the open drawer -->
    <div
      v-if="drawerOpen"
      class="fixed inset-0 z-30 md:hidden"
      style="background: rgba(0, 0, 0, 0.4)"
      aria-hidden="true"
      @click="drawerOpen = false"
    />

    <!-- Navigation: a drawer on phones, the sidebar from md up -->
    <aside
      id="app-navigation"
      class="no-print fixed inset-y-0 left-0 z-40 w-64 shrink-0 flex-col border-r md:static md:z-auto md:flex md:w-60"
      :class="drawerOpen ? 'flex' : 'hidden'"
      style="background: var(--color-surface); border-color: var(--color-border)"
    >
      <div class="flex items-center gap-2 px-5 py-5">
        <span class="text-xl">⚖️</span>
        <span class="text-lg font-semibold" style="color: var(--color-primary)">Hukuk Asistanı</span>
        <button
          type="button" class="ml-auto px-2 text-lg md:hidden" aria-label="Menüyü kapat"
          @click="drawerOpen = false"
        >
          ✕
        </button>
      </div>

      <nav class="flex-1 space-y-1 overflow-y-auto px-3">
        <router-link
          v-for="item in navItems"
          :key="item.name"
          :to="item.to"
          class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors"
          active-class="router-link-active-custom"
          :style="isActive(item, $route.name) ? ACTIVE : IDLE"
        >
          <span>{{ item.icon }}</span>
          <span>{{ item.label }}</span>
        </router-link>
      </nav>

      <div class="border-t px-3 py-3" style="border-color: var(--color-border)">
        <router-link
          v-if="auth.user?.is_staff"
          to="/admin"
          class="mb-1 flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium"
          :style="typeof $route.name === 'string' && $route.name.startsWith('admin-') ? ACTIVE : IDLE"
        >
          <span>🛠️</span>
          <span>Admin Paneli</span>
        </router-link>
        <router-link
          to="/bildirimler"
          class="mb-1 flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium"
          :style="$route.name === 'notifications' ? ACTIVE : IDLE"
        >
          <span>🔔</span>
          <span>Bildirimler</span>
          <span
            v-if="notifications.unread > 0"
            class="ml-auto rounded-full px-1.5 text-xs font-semibold"
            style="background: var(--color-danger); color: white"
            :aria-label="`${notifications.unread} okunmamış bildirim`"
          >
            {{ notifications.unread }}
          </span>
        </router-link>
        <router-link
          to="/ayarlar"
          class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium"
          :style="$route.name === 'settings' ? ACTIVE : IDLE"
        >
          <span>⚙️</span>
          <span>Ayarlar</span>
        </router-link>
      </div>

      <div class="flex items-center gap-3 border-t px-4 py-4" style="border-color: var(--color-border)">
        <div
          class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-xs font-semibold"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
        >
          {{ initials }}
        </div>
        <div class="min-w-0 flex-1">
          <div class="truncate text-sm font-medium">{{ auth.user?.email }}</div>
          <div class="text-xs" style="color: var(--color-text-muted)">{{ tierLabel }}</div>
        </div>
        <button
          title="Çıkış yap"
          class="rounded-md px-2 py-1 text-xs"
          style="color: var(--color-text-muted)"
          @click="onLogout"
        >
          Çıkış
        </button>
      </div>
    </aside>

    <!-- Main content -->
    <main class="min-h-0 min-w-0 flex-1 overflow-y-auto">
      <router-view />
    </main>
  </div>
</template>
