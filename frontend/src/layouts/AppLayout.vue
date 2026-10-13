<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import { useNotificationStore } from '@/stores/notifications'

const auth = useAuthStore()
const notifications = useNotificationStore()
const router = useRouter()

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
  { name: 'library', to: '/kutuphane', label: 'Kütüphane', icon: '📚' },
  { name: 'tasks', to: '/gorevler', label: 'Görevler', icon: '📅' },
  { name: 'calculators', to: '/hesaplama-araclari', label: 'Hesaplama Araçları', icon: '🧮' },
]

function isActive(item: (typeof navItems)[number], routeName: unknown) {
  return item.match ? item.match.includes(routeName as string) : routeName === item.name
}
</script>

<template>
  <div class="flex h-screen" style="background: var(--color-bg)">
    <!-- Left sidebar -->
    <aside
      class="flex w-60 shrink-0 flex-col border-r"
      style="background: var(--color-surface); border-color: var(--color-border)"
    >
      <div class="flex items-center gap-2 px-5 py-5">
        <span class="text-xl">⚖️</span>
        <span class="text-lg font-semibold" style="color: var(--color-primary)">Hukuk Asistanı</span>
      </div>

      <nav class="flex-1 space-y-1 px-3">
        <router-link
          v-for="item in navItems"
          :key="item.name"
          :to="item.to"
          class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors"
          active-class="router-link-active-custom"
          :style="
            isActive(item, $route.name)
              ? `background: var(--color-primary); color: var(--color-primary-contrast)`
              : `color: var(--color-text)`
          "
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
          :style="
            typeof $route.name === 'string' && $route.name.startsWith('admin-')
              ? `background: var(--color-primary); color: var(--color-primary-contrast)`
              : `color: var(--color-text)`
          "
        >
          <span>🛠️</span>
          <span>Admin Paneli</span>
        </router-link>
        <router-link
          to="/bildirimler"
          class="mb-1 flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium"
          :style="
            $route.name === 'notifications'
              ? `background: var(--color-primary); color: var(--color-primary-contrast)`
              : `color: var(--color-text)`
          "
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
          :style="
            $route.name === 'settings'
              ? `background: var(--color-primary); color: var(--color-primary-contrast)`
              : `color: var(--color-text)`
          "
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
    <main class="min-w-0 flex-1 overflow-y-auto">
      <router-view />
    </main>
  </div>
</template>
