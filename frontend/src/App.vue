<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { errorMessage } from './api/http'
import { loginLocation } from './router'
import { useCatalogHeadStore } from './stores/catalogHead'
import { useSessionStore } from './stores/session'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const catalog = useCatalogHeadStore()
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
  <div class="app-shell">
    <template v-if="showWorkspace">
      <header class="top-bar">
        <RouterLink to="/" class="brand" aria-label="国土空间数据研究平台首页">
          <span class="mark" aria-hidden="true">◈</span>
          <span>国土空间数据研究平台<small>COUNTY LAND OBSERVATORY</small></span>
        </RouterLink>
        <nav aria-label="工作区">
          <RouterLink to="/">指挥中心</RouterLink>
          <RouterLink to="/map">三维专题地图</RouterLink>
          <RouterLink to="/analysis">数据分析室</RouterLink>
          <RouterLink to="/assistant">AI 工作台</RouterLink>
          <RouterLink to="/data">数据接入中心</RouterLink>
        </nav>
        <div class="account">
          <span v-if="catalog.head" class="version" :title="`目录修订 ${catalog.head.revision}`">快照 #{{ catalog.head.snapshot_id }}</span>
          <span v-else class="version">{{ catalog.problem ? '快照读取失败' : '读取资料目录…' }}</span>
          <span class="account-name">{{ session.username }}</span>
          <button type="button" aria-label="退出登录" :disabled="signingOut" @click="signOut">退出</button>
          <span v-if="logoutProblem" class="warning" role="alert">{{ logoutProblem }}</span>
        </div>
      </header>
      <main class="content"><RouterView /></main>
    </template>
    <main v-else-if="route.meta.public"><RouterView /></main>
    <p v-else class="waiting" role="status">正在检查本地会话…</p>
  </div>
</template>

<style scoped>
.app-shell { min-height: 100vh; display: flex; flex-direction: column; }
.top-bar { display: flex; align-items: center; flex-wrap: wrap; gap: .7rem 1.5rem; margin: 12px; padding: .68rem 1rem; background: #0a1625; border: 1px solid #254150; }
.brand { display: flex; align-items: center; gap: .45rem; color: #d8f6fd; text-decoration: none; font-size: .94rem; font-weight: 700; white-space: nowrap; }
.brand small { display: block; margin-top: .2rem; font: .59rem Consolas, monospace; letter-spacing: .14em; color: #83b8cb; }
.mark { color: #74e8f4; font-size: 1.6rem; }
nav { display: flex; gap: .15rem; flex-wrap: wrap; }
nav a { color: #b5cbdb; text-decoration: none; font-size: .84rem; padding: .52rem .58rem; border-bottom: 1px solid transparent; }
nav a.router-link-exact-active { color: #a2f3f9; background: #142c3a; border-bottom-color: #6adae7; }
.account { display: flex; align-items: center; gap: .65rem; margin-left: auto; flex-wrap: wrap; font-size: .8rem; }
.version { font: .75rem Consolas, 'Microsoft YaHei', monospace; color: #8de3ed; white-space: nowrap; }
.account-name { max-width: 8rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
button { background: transparent; border: 1px solid #486477; color: inherit; border-radius: 3px; padding: .32rem .62rem; cursor: pointer; }
button:disabled { opacity: .55; }
button:focus-visible, a:focus-visible { outline: 2px solid #a3edf3; outline-offset: 2px; }
.warning { color: #ffd18a; }
.content { flex: 1; padding: 0 12px 12px; }
.waiting { padding: 2rem; color: #adcadb; }
@media (max-width: 760px) { nav { order: 3; width: 100%; } }
</style>
