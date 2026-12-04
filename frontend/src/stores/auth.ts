import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import * as authApi from '@/api/auth'
import { clearTokens, getAccessToken, setTokens } from '@/api/client'
import type { User } from '@/api/types'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const initialized = ref(false)
  const loading = ref(false)
  const error = ref<string | null>(null)

  const isAuthenticated = computed(() => !!user.value)
  // The AI summary and the other paid features are for the paid plans.
  const isSubscribed = computed(() => user.value?.tier === 'pro' || user.value?.tier === 'enterprise')

  async function init() {
    if (initialized.value) return
    if (getAccessToken()) {
      try {
        user.value = await authApi.fetchMe()
      } catch {
        clearTokens()
        user.value = null
      }
    }
    initialized.value = true
  }

  async function login(email: string, password: string) {
    loading.value = true
    error.value = null
    try {
      const { access, refresh } = await authApi.login({ email, password })
      setTokens(access, refresh)
      user.value = await authApi.fetchMe()
      return true
    } catch (e: any) {
      // 429 carries its own explanation; anything else is a wrong address or password.
      error.value = e?.response?.status === 429 && e.response.data?.detail
        ? e.response.data.detail
        : 'Giriş başarısız. E-posta veya şifre hatalı.'
      return false
    } finally {
      loading.value = false
    }
  }

  async function register(payload: authApi.RegisterPayload) {
    loading.value = true
    error.value = null
    try {
      const { user: newUser, access, refresh } = await authApi.register(payload)
      setTokens(access, refresh)
      user.value = newUser
      return true
    } catch (e: any) {
      const data = e?.response?.data
      error.value = data ? Object.values(data).flat().join(' ') : 'Kayıt başarısız.'
      return false
    } finally {
      loading.value = false
    }
  }

  function logout() {
    clearTokens()
    user.value = null
  }

  return { user, isAuthenticated, isSubscribed, initialized, loading, error, init, login, register, logout }
})
