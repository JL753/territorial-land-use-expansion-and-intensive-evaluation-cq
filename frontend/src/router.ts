import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: () => import('./views/Home.vue') },
    { path: '/data', component: () => import('./views/DataCenter.vue') },
    { path: '/map', component: () => import('./views/MapPlaceholder.vue') },
    { path: '/analysis', component: () => import('./views/AnalysisPlaceholder.vue') },
    { path: '/assistant', component: () => import('./views/AssistantPlaceholder.vue') },
  ],
})

export default router
