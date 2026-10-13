import client from './client'
import type { Country, Source } from './types'

export async function listCountries() {
  const res = await client.get<Country[]>('/jurisdictions/countries/')
  return res.data
}

export async function listSources() {
  const res = await client.get<Source[]>('/jurisdictions/sources/')
  return res.data
}
