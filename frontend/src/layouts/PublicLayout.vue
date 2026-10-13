<script setup lang="ts">
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()

const links = [
  { to: '/fiyatlar', label: 'Planlar' },
  { to: '/hesaplama', label: 'Hesaplama Araçları' },
  { to: '/yardim', label: 'Yardım' },
]
</script>

<template>
  <div class="flex min-h-screen flex-col" style="background: var(--color-bg)">
    <header class="no-print border-b" style="background: var(--color-surface); border-color: var(--color-border)">
      <div class="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 sm:px-6">
        <router-link to="/" class="text-lg font-semibold" style="color: var(--color-primary)">⚖️ Hukuk Asistanı</router-link>
        <nav class="flex flex-wrap gap-x-4 gap-y-1 text-sm" aria-label="Site">
          <router-link v-for="link in links" :key="link.to" :to="link.to" style="color: var(--color-text)">
            {{ link.label }}
          </router-link>
        </nav>
        <div class="ml-auto flex items-center gap-3 text-sm">
          <router-link
            v-if="auth.isAuthenticated" to="/arama" class="rounded-lg px-3 py-1.5 font-medium"
            style="background: var(--color-primary); color: var(--color-primary-contrast)"
          >
            Uygulamaya git
          </router-link>
          <template v-else>
            <router-link to="/login" style="color: var(--color-primary)">Giriş yap</router-link>
            <router-link
              to="/register" class="rounded-lg px-3 py-1.5 font-medium"
              style="background: var(--color-primary); color: var(--color-primary-contrast)"
            >
              Ücretsiz dene
            </router-link>
          </template>
        </div>
      </div>
    </header>

    <main class="min-w-0 flex-1">
      <router-view />
    </main>

    <footer class="no-print border-t" style="border-color: var(--color-border)">
      <div
        class="mx-auto flex max-w-5xl flex-wrap gap-x-5 gap-y-1 px-4 py-5 text-xs sm:px-6"
        style="color: var(--color-text-muted)"
      >
        <router-link to="/kosullar">Kullanım Koşulları</router-link>
        <router-link to="/gizlilik">Gizlilik Politikası</router-link>
        <router-link to="/kvkk">KVKK Aydınlatma Metni</router-link>
        <router-link to="/yardim">Yardım</router-link>
        <span class="sm:ml-auto">Hukuk Asistanı hukuki tavsiye vermez; bir araştırma aracıdır.</span>
      </div>
    </footer>
  </div>
</template>
