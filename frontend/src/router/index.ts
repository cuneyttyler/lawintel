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
      path: '/sifremi-unuttum',
      name: 'forgot-password',
      component: () => import('@/views/ForgotPasswordView.vue'),
      meta: { public: true },
    },
    {
      path: '/sifre-sifirla',
      name: 'reset-password',
      component: () => import('@/views/ResetPasswordView.vue'),
      meta: { public: true },
    },
    {
      // Opened from an e-mail, in whatever browser that happens to be.
      path: '/eposta-dogrula',
      name: 'verify-email',
      component: () => import('@/views/VerifyEmailView.vue'),
      meta: { open: true },
    },
    {
      // The public site. `open` pages are for everyone, signed in or not.
      path: '/',
      component: () => import('@/layouts/PublicLayout.vue'),
      meta: { open: true },
      children: [
        { path: '', redirect: { name: 'search' } },
        { path: 'about', name: 'about', component: () => import('@/views/public/LandingView.vue') },
        { path: 'fiyatlar', name: 'pricing', component: () => import('@/views/public/PricingView.vue') },
        { path: 'yardim', name: 'help', component: () => import('@/views/public/HelpView.vue') },
        { path: 'hesaplama', name: 'public-calculators', component: () => import('@/views/CalculatorsView.vue') },
        { path: 'kosullar', name: 'terms', component: () => import('@/views/public/LegalView.vue'), props: { doc: 'kosullar' } },
        { path: 'gizlilik', name: 'privacy', component: () => import('@/views/public/LegalView.vue'), props: { doc: 'gizlilik' } },
        { path: 'kvkk', name: 'kvkk', component: () => import('@/views/public/LegalView.vue'), props: { doc: 'kvkk' } },
      ],
    },
    {
      path: '/',
      component: () => import('@/layouts/AppLayout.vue'),
      children: [
        {
          path: 'arama',
          name: 'search',
          component: () => import('@/views/SearchView.vue'),
          meta: { open: true },
        },
        {
          path: 'mevzuat',
          name: 'mevzuat-search',
          component: () => import('@/views/MevzuatSearchView.vue'),
          meta: { open: true },
        },
        {
          path: 'arama-gecmisi',
          name: 'search-history',
          component: () => import('@/views/SearchHistoryView.vue'),
        },
        {
          path: 'karar/:id',
          name: 'document-detail',
          component: () => import('@/views/DocumentDetailView.vue'),
          meta: { open: true },
          props: true,
        },
        {
          path: 'sohbet/:id?',
          name: 'chat',
          component: () => import('@/views/ChatView.vue'),
          meta: { open: true },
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
          meta: { open: true },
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
            {
              path: 'usage',
              name: 'admin-usage',
              component: () => import('@/views/admin/AdminUsageView.vue'),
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

  if (to.meta.open) return true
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
