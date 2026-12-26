<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { errorMessage } from './api/http'
import ResearchPage from './views/ResearchPage.vue'
import WorkspaceFrame from './components/workspace/WorkspaceFrame.vue'
import { loginLocation } from './router'
import { useCatalogHeadStore } from './stores/catalogHead'
import { useSessionStore } from './stores/session'
import { useThemeStore } from './stores/theme'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const catalog = useCatalogHeadStore()
useThemeStore().init()
const showWorkspace = computed(() => session.authenticated && route.matched.length > 0 && !route.meta.public)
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
  <WorkspaceFrame v-if="showWorkspace" :signing-out="signingOut" :logout-problem="logoutProblem" @logout="signOut">
    <ResearchPage />
  </WorkspaceFrame>
  <main v-else-if="route.meta.public"><RouterView /></main>
  <p v-else class="waiting" role="status">正在检查本地会话…</p>
</template>

<style scoped>
.waiting { padding: 2rem; color: var(--text-muted); }
</style>
