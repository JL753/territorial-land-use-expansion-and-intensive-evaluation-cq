<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useCatalogHeadStore } from '../../stores/catalogHead'
import { useSelectionStore } from '../../stores/selection'
import { useSessionStore } from '../../stores/session'
import ThemeSwitcher from '../ui/ThemeSwitcher.vue'
import ToastHost from '../ui/ToastHost.vue'
import UiButton from '../ui/UiButton.vue'
import CommandPalette from './CommandPalette.vue'
import ServiceStatus from './ServiceStatus.vue'
import WorkspaceNav from './WorkspaceNav.vue'
import { workspaceNavigation } from './navigation'
import '../../styles/shell.css'

defineProps<{ signingOut: boolean; logoutProblem: string }>()
defineEmits<{ logout: [] }>()
const route = useRoute()
const router = useRouter()
const hasAssistant = computed(() => router.getRoutes().some((item) => item.path === '/assistant'))
const catalog = useCatalogHeadStore()
const research = useSelectionStore()
const session = useSessionStore()
const title = computed(() => workspaceNavigation.find((item) => item.path === route.path)?.title ?? '研究工作区')
const contextPending = computed(() => {
  const requestedRun = route.query.run_id
  const requestedSnapshot = route.query.snapshot_id
  return typeof requestedRun === 'string' && requestedRun !== String(research.runId ?? '')
    || typeof requestedSnapshot === 'string' && requestedSnapshot !== String(research.snapshotId ?? '')
})
const contextSnapshot = computed(() => contextPending.value ? null : research.snapshotId ?? catalog.head?.snapshot_id ?? null)
const drawer = ref<HTMLDialogElement>()
const drawerOpen = ref(false)
const main = ref<HTMLElement>()

function toggleNav(open: boolean) {
  if (open) { drawer.value?.showModal(); drawerOpen.value = Boolean(drawer.value?.open) }
  else if (drawer.value?.open) drawer.value.close()
}
function focusMain() { main.value?.focus() }
async function navigate() {
  if (!drawerOpen.value) return
  toggleNav(false)
  await nextTick()
  focusMain()
}
watch(() => route.path, () => toggleNav(false))
</script>

<template>
  <div class="workspace-shell">
    <a href="#workspace-content" class="workspace-skip" @click.prevent="focusMain">跳到正文</a>
    <aside class="workspace-sidebar">
      <WorkspaceNav />
      <div class="workspace-sidebar-footer"><span aria-hidden="true"></span><div class="workspace-nav-text">本地研究工作区<small>LOCAL SESSION</small></div></div>
    </aside>
    <div class="workspace-main">
      <header class="workspace-toolbar">
        <UiButton class="workspace-menu" variant="ghost" aria-label="打开研究导航" aria-controls="workspace-nav-drawer" :aria-expanded="drawerOpen" @click="toggleNav(true)"><span aria-hidden="true">☰</span></UiButton>
        <div class="workspace-crumb"><span>国土空间研究 /</span> <strong>{{ title }}</strong></div>
        <div v-if="contextPending" class="workspace-context" role="group" aria-label="当前研究上下文">
          <span role="status">正在校验研究链接…</span>
        </div>
        <div v-else-if="contextSnapshot !== null || research.runId !== null" class="workspace-context" role="group" aria-label="当前研究上下文">
          <span v-if="contextSnapshot !== null" class="workspace-context-primary">快照 #{{ contextSnapshot }}</span>
          <span v-if="research.runId !== null" class="workspace-context-primary">运行 #{{ research.runId }}</span>
          <span v-if="research.regionCode" class="workspace-context-detail">区县 {{ research.regionCode }}</span>
          <span v-if="research.year !== null" class="workspace-context-detail">年份 {{ research.year }}</span>
          <span v-if="research.metric" class="workspace-context-detail">指标 {{ research.metric }}</span>
        </div>
        <span v-else class="workspace-snapshot" role="status">{{ catalog.problem ? '快照读取失败' : '读取资料目录…' }}</span>
        <CommandPalette />
        <div class="workspace-actions">
          <ThemeSwitcher />
          <ServiceStatus />
          <span class="workspace-account" :title="session.username ?? ''">{{ session.username }}</span>
          <UiButton aria-label="退出登录" :loading="signingOut" @click="$emit('logout')">退出</UiButton>
        </div>
      </header>
      <p v-if="logoutProblem" class="workspace-logout-problem" role="alert">{{ logoutProblem }}</p>
      <main id="workspace-content" ref="main" class="workspace-content" tabindex="-1"><ToastHost /><slot /></main>
    </div>
    <RouterLink v-if="hasAssistant && route.path !== '/assistant'" to="/assistant" class="workspace-ai-entry" aria-label="打开 AI 研究助手">
      <svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M12 2v5m0 10v5M2 12h5m10 0h5M5 5l3 3m8 8 3 3M5 19l3-3m8-8 3-3"/><circle cx="12" cy="12" r="4"/></svg>
      <span>AI 研究助手</span>
    </RouterLink>
    <dialog id="workspace-nav-drawer" ref="drawer" class="workspace-drawer" aria-label="研究导航" @close="drawerOpen = false" @click.self="toggleNav(false)">
      <div class="workspace-drawer-inner">
        <UiButton class="workspace-drawer-close" aria-label="关闭研究导航" autofocus @click="toggleNav(false)"><span aria-hidden="true">×</span></UiButton>
        <WorkspaceNav v-if="drawerOpen" @navigate="navigate" />
      </div>
    </dialog>
  </div>
</template>
