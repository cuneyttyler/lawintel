<script setup lang="ts">
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const year = new Date().getFullYear()

const links = [
  { to: '/fiyatlar', label: 'Planlar' },
  { to: '/hesaplama', label: 'Hesaplama Araçları' },
  { to: '/yardim', label: 'Yardım' },
]
</script>

<template>
  <div class="flex min-h-screen flex-col" style="background: var(--color-bg)">
    <header
      class="no-print sticky top-0 z-30 border-b backdrop-blur"
      style="background: color-mix(in srgb, var(--color-surface) 88%, transparent); border-color: var(--color-border)"
    >
      <div class="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-5 py-3 sm:px-8">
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
        class="mx-auto flex max-w-6xl flex-wrap gap-x-5 gap-y-1 px-5 py-6 text-xs sm:px-8"
        style="color: var(--color-text-muted)"
      >
        <router-link to="/kosullar">Kullanım Koşulları</router-link>
        <router-link to="/gizlilik">Gizlilik Politikası</router-link>
        <router-link to="/kvkk">KVKK Aydınlatma Metni</router-link>
        <router-link to="/yardim">Yardım</router-link>
        <span class="sm:ml-auto">© {{ year }} Hukuk Asistanı. Hukuki tavsiye vermez; bir araştırma aracıdır.</span>
      </div>
    </footer>
  </div>
</template>
