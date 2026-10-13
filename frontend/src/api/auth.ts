import client from './client'
import type { User } from './types'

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
