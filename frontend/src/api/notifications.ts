import client from './client'

export interface AppNotification {
  id: string
  kind: 'new_document' | 'hearing' | 'sync_problem'
  title: string
  body: string
  /** An in-app path to open, or empty. */
  link: string
  created_at: string
  read_at: string | null
}

export async function listNotifications() {
  const res = await client.get<{ results: AppNotification[]; unread: number }>('/notifications/')
  return res.data
}

export async function markRead(id: string) {
  const res = await client.post<AppNotification>(`/notifications/${id}/read/`)
  return res.data
}

export async function markAllRead() {
  await client.post('/notifications/read_all/')
}
