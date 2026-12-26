<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { errorMessage } from './api/http'
import WorkspaceFrame from './components/workspace/WorkspaceFrame.vue'
import { loginLocation } from './router'
import { useCatalogHeadStore } from './stores/catalogHead'
import { useSessionStore } from './stores/session'
import { useThemeStore } from './stores/theme'

const ArchiveExplorer = defineAsyncComponent(() => import('./components/atlas/ArchiveExplorer.vue'))
const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const catalog = useCatalogHeadStore()
useThemeStore().init()
const showWorkspace = computed(() => session.authenticated && route.matched.length > 0 && !route.meta.public)
const studio = computed(() => showWorkspace.value && route.meta.studio && route.query.source !== 'live')
const signingOut = ref(false)
const logoutProblem = ref('')

watch(showWorkspace, (visible) => {
  if (visible) void catalog.refresh()
}, { immediate: true })

watch(() => session.authenticated, (signedIn) => {
  if (!signedIn && route.matched.length && !route.meta.public && !signingOut.value) {
    void router.replace(loginLocation(route.fullPath))
  }
})

async function signOut() {
  if (signingOut.value) return
  signingOut.value = true
  logoutProblem.value = ''
  try {
    await session.logout()
    await router.replace({ name: 'login' })
  } catch (error) {
    if (!session.authenticated) await router.replace({ name: 'login' })
    else logoutProblem.value = errorMessage(error)
  } finally {
    signingOut.value = false
  }
}
</script>

<template>
  <template v-if="studio">
    <p v-if="logoutProblem" role="alert">{{ logoutProblem }}</p>
    <ArchiveExplorer @logout="signOut" />
  </template>
  <WorkspaceFrame v-else-if="showWorkspace" :signing-out="signingOut" :logout-problem="logoutProblem" @logout="signOut">
    <RouterView />
  </WorkspaceFrame>
  <main v-else-if="route.meta.public"><RouterView /></main>
  <p v-else class="waiting" role="status">正在检查本地会话…</p>
</template>

<style scoped>
.waiting { padding: 2rem; color: var(--text-muted); }
</style>
