import { createRouter, createWebHistory, type Router, type RouterHistory } from 'vue-router'
import { useSessionStore } from './stores/session'

export function loginLocation(next: string) {
  return { name: 'login', query: { next }, replace: true }
}

export function safeReturnPath(next: unknown, router: Router): string {
  if (typeof next !== 'string' || !next.startsWith('/') || next.startsWith('//') || /[\\\x00-\x20\x7f]/.test(next)) return '/'
  const path = next.split(/[?#]/, 1)[0]
  return router.getRoutes().some((route) => !route.meta.public && route.path === path) ? next : '/'
}

export function createAppRouter(history: RouterHistory = createWebHistory()): Router {
  const router = createRouter({
    history,
    routes: [
      { path: '/', name: 'home', meta: { layout: 'map' }, component: () => import('./views/Home.vue') },
      { path: '/data', name: 'data', props: (route) => ({ initialSection: typeof route.query.section === 'string' ? route.query.section : undefined }), component: () => import('./views/DataCenter.vue') },
      { path: '/map', name: 'map', meta: { layout: 'map' }, component: () => import('./views/MapPage.vue') },
      { path: '/analysis', name: 'analysis', component: () => import('./views/AnalysisRoom.vue') },
      { path: '/assistant', name: 'assistant', component: () => import('./views/AssistantPage.vue') },
      { path: '/reports', name: 'reports', component: () => import('./views/ReportCenter.vue') },
      { path: '/login', name: 'login', meta: { public: true }, component: () => import('./views/Login.vue') },
    ],
  })
  router.beforeEach(async (to) => {
    const session = useSessionStore()
    await session.ensureSession()
    if (to.meta.public) return session.authenticated ? safeReturnPath(to.query.next, router) : true
    if (!session.authenticated) return loginLocation(to.fullPath)
    if (!to.matched.length) return { name: 'home' }
    return true
  })
  return router
}

export default createAppRouter()
