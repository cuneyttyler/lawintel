import client from './client'
import type { CaseFile, Paginated, UyapBridgeDevice, UyapBridgeDeviceCreated } from './types'

export async function listDevices() {
  const res = await client.get<Paginated<UyapBridgeDevice> | UyapBridgeDevice[]>('/uyap/devices/')
  const data = res.data
  return Array.isArray(data) ? data : data.results
}

export async function createDevice(name: string) {
  const res = await client.post<UyapBridgeDeviceCreated>('/uyap/devices/', { name })
  return res.data
}

export async function revokeDevice(id: string) {
  await client.delete(`/uyap/devices/${id}/`)
}

export async function listCaseFiles() {
  const res = await client.get<Paginated<CaseFile> | CaseFile[]>('/uyap/case-files/')
  const data = res.data
  return Array.isArray(data) ? data : data.results
}
