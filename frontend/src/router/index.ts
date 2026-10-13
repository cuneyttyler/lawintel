import { createRouter, createWebHistory } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
      meta: { public: true },
    },
    {
      path: '/register',
      name: 'register',
      component: () => import('@/views/RegisterView.vue'),
      meta: { public: true },
    },
    {
      path: '/',
      component: () => import('@/layouts/AppLayout.vue'),
      children: [
        { path: '', redirect: { name: 'search' } },
        {
          path: 'arama',
          name: 'search',
          component: () => import('@/views/SearchView.vue'),
        },
        {
          path: 'mevzuat',
          name: 'mevzuat-search',
          component: () => import('@/views/MevzuatSearchView.vue'),
        },
        {
          path: 'karar/:id',
          name: 'document-detail',
          component: () => import('@/views/DocumentDetailView.vue'),
          props: true,
        },
        {
          path: 'sohbet/:id?',
          name: 'chat',
          component: () => import('@/views/ChatView.vue'),
          props: true,
        },
        {
          path: 'dosyalarim',
          name: 'matters',
          component: () => import('@/views/MattersView.vue'),
        },
        {
          path: 'dosyalarim/:id',
          name: 'matter-detail',
          component: () => import('@/views/MatterDetailView.vue'),
          props: true,
        },
        {
          path: 'belgelerim',
          name: 'uploads',
          component: () => import('@/views/UploadsView.vue'),
        },
        {
          path: 'belgelerim/:id',
          name: 'upload-detail',
          component: () => import('@/views/UploadDetailView.vue'),
          props: true,
        },
        {
          path: 'dilekceler',
          name: 'drafts',
          component: () => import('@/views/DraftsView.vue'),
        },
        {
          path: 'dilekceler/:id',
          name: 'draft-editor',
          component: () => import('@/views/DraftEditorView.vue'),
          props: true,
        },
        {
          path: 'kutuphane',
          name: 'library',
          component: () => import('@/views/LibraryView.vue'),
        },
        {
          path: 'gorevler',
          name: 'tasks',
          component: () => import('@/views/TasksView.vue'),
        },
        {
          path: 'hesaplama-araclari',
          name: 'calculators',
          component: () => import('@/views/CalculatorsView.vue'),
        },
        {
          path: 'bildirimler',
          name: 'notifications',
          component: () => import('@/views/NotificationsView.vue'),
        },
        {
          path: 'ayarlar',
          name: 'settings',
          component: () => import('@/views/SettingsView.vue'),
        },
        {
          path: 'admin',
          component: () => import('@/views/AdminPanelView.vue'),
          meta: { requiresStaff: true },
          children: [
            { path: '', redirect: { name: 'admin-crawler' } },
            {
              path: 'crawler',
              name: 'admin-crawler',
              component: () => import('@/views/admin/AdminCrawlerView.vue'),
            },
            {
              path: 'llm',
              name: 'admin-llm',
              component: () => import('@/views/admin/AdminLLMView.vue'),
            },
          ],
        },
      ],
    },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  await auth.init()

  if (!to.meta.public && !auth.isAuthenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.meta.public && auth.isAuthenticated) {
    return { name: 'search' }
  }
  if (to.meta.requiresStaff && !auth.user?.is_staff) {
    return { name: 'search' }
  }
  return true
})

export default router
