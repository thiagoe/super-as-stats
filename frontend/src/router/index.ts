import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', component: () => import('../views/LoginView.vue'), meta: { public: true } },
    { path: '/', redirect: '/top-as' },
    { path: '/top-as', component: () => import('../views/TopAsView.vue') },
    { path: '/ver-as', component: () => import('../views/VerAsView.vue') },
    { path: '/uso-do-link', component: () => import('../views/UsoDoLinkView.vue') },
    { path: '/config', component: () => import('../views/ConfigView.vue'), meta: { adminOnly: true } },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()

  if (!auth.isAuthenticated) {
    try {
      await auth.refresh()
    } catch { /* not logged in */ }
  }

  if (!auth.isAuthenticated && !to.meta.public) {
    return '/login'
  }
  if (to.meta.adminOnly && !auth.isAdmin) {
    return '/'
  }
})

export default router
