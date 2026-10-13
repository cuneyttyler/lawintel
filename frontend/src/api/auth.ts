import client from './client'
import type { PlanCatalogue, Usage, User } from './types'

export interface LoginPayload {
  email: string
  password: string
}

export interface RegisterPayload {
  email: string
  username: string
  password: string
  first_name?: string
  last_name?: string
  accept_terms: boolean
}

export async function login(payload: LoginPayload) {
  const res = await client.post<{ access: string; refresh: string }>('/auth/login/', payload)
  return res.data
}

export async function register(payload: RegisterPayload) {
  const res = await client.post<{ user: User; access: string; refresh: string }>('/auth/register/', payload)
  return res.data
}

export async function fetchMe() {
  const res = await client.get<User>('/auth/me/')
  return res.data
}

export async function updateMe(payload: Partial<Pick<User, 'default_response_mode' | 'first_name' | 'last_name'>>) {
  const res = await client.patch<User>('/auth/me/', payload)
  return res.data
}

export async function verifyEmail(token: string) {
  const res = await client.post<{ email: string; verified: boolean }>('/auth/verify-email/', { token })
  return res.data
}

export async function resendVerification() {
  await client.post('/auth/resend-verification/')
}

export async function requestPasswordReset(email: string) {
  await client.post('/auth/password-reset/', { email })
}

export async function confirmPasswordReset(uid: string, token: string, password: string) {
  await client.post('/auth/password-reset/confirm/', { uid, token, password })
}

export async function changePassword(currentPassword: string, newPassword: string) {
  const res = await client.post<{ access: string; refresh: string }>('/auth/password-change/', {
    current_password: currentPassword, new_password: newPassword,
  })
  return res.data
}

export async function deleteAccount(password: string) {
  await client.delete('/auth/me/', { data: { password } })
}

export async function fetchUsage() {
  const res = await client.get<Usage>('/auth/usage/')
  return res.data
}

export async function fetchPlans() {
  const res = await client.get<PlanCatalogue>('/auth/plans/')
  return res.data
}
