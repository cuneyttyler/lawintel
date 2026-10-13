import client from './client'

export interface AIProvider {
  value: string
  label: string
}

export interface AIProviderConfig {
  id: string
  provider: string
  provider_display: string
  model: string
  key_hint: string
  is_active: boolean
  updated_at: string
}

export async function listProviders() {
  const res = await client.get<AIProvider[]>('/chat/admin/ai-config/providers/')
  return res.data
}

export async function getActiveConfig() {
  const res = await client.get<AIProviderConfig | null>('/chat/admin/ai-config/')
  return res.data
}

export async function listModels(provider: string, apiKey: string) {
  const res = await client.get<{ models: string[] }>('/chat/admin/ai-config/models/', {
    params: { provider, api_key: apiKey },
  })
  return res.data.models
}

export async function saveConfig(provider: string, model: string, apiKey: string) {
  const res = await client.post<AIProviderConfig>('/chat/admin/ai-config/', {
    provider, model, api_key: apiKey,
  })
  return res.data
}
