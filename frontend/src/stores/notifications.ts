import { ref } from 'vue'
import { defineStore } from 'pinia'

import { listNotifications } from '@/api/notifications'

/** Just the unread count, for the badge in the sidebar; the list itself lives in NotificationsView. */
export const useNotificationStore = defineStore('notifications', () => {
  const unread = ref(0)

  async function refresh() {
    try {
      unread.value = (await listNotifications()).unread
    } catch {
      // The badge is a convenience; a failed refresh must not disturb the page.
    }
  }

  return { unread, refresh }
})
