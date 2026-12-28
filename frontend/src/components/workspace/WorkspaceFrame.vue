<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useCatalogHeadStore } from '../../stores/catalogHead'
import { useSessionStore } from '../../stores/session'
import ThemeSwitcher from '../ui/ThemeSwitcher.vue'
import ToastHost from '../ui/ToastHost.vue'
import UiButton from '../ui/UiButton.vue'
import CommandPalette from './CommandPalette.vue'
import ServiceStatus from './ServiceStatus.vue'
import WorkspaceNav from './WorkspaceNav.vue'
import UiDialog from '../ui/UiDialog.vue'
import { provideWorkspace } from './useWorkspace'
import { utilityItems, workspaceNavigation } from './navigation'
import '../../styles/shell.css'

defineProps<{ signingOut: boolean; logoutProblem: string }>()
defineEmits<{ logout: [] }>()
const route = useRoute()
const router = useRouter()
const hasAssistant = computed(() => router.getRoutes().some((item) => item.path === '/assistant'))
const catalog = useCatalogHeadStore()
const session = useSessionStore()
const { section, utility, usingAtlas, archive, account, link } = provideWorkspace()
const title = computed(() => utilityItems.find(item=>item.page===utility.value)?.title ??
  workspaceNavigation.find(item=>item.path===section.value)?.title)
const localGeo = computed(() => route.path==='/data' && route.query.section==='local' && !archive.value)
const snapshot = computed(() => {
  if (localGeo.value) return '独立核验'
  if (usingAtlas.value) return '快照 #3'
  if (catalog.head) return '快照 #' + catalog.head.snapshot_id
  return catalog.problem ? '快照读取失败' : '读取资料目录…'
})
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
watch([() => route.path, section, utility, archive], () => {
  toggleNav(false)
  if (route.query.page !== '1') account.value = false
  if (typeof window.scrollTo === 'function' && window.scrollY > 0) window.scrollTo(0,0)
})
</script>

<template>
  <div class="workspace-shell" :data-module="section" :data-source="utility ? 'tools' : archive ? 'archive' : 'live'">
    <a href="#workspace-content" class="workspace-skip" @click.prevent="focusMain">跳到正文</a>
    <aside class="workspace-sidebar">
      <WorkspaceNav />
      <div class="workspace-sidebar-footer"><span aria-hidden="true"></span><div class="workspace-nav-text" :title="session.username || undefined"><span class="session-name">{{ session.username }}</span><small>{{ snapshot }}</small></div></div>
    </aside>
    <div class="workspace-main">
      <header class="workspace-toolbar">
        <UiButton class="workspace-menu" variant="ghost" aria-label="打开研究导航" aria-controls="workspace-nav-drawer" :aria-expanded="drawerOpen" @click="toggleNav(true)"><span aria-hidden="true">☰</span></UiButton>
        <div class="workspace-crumb"><strong>{{ title }}</strong></div>
        <div v-if="!utility" class="scope-switch" role="group" aria-label="数据来源">
          <button :aria-pressed="archive" @click="!archive && router.push(link(section,true))">重庆图集</button>
          <button :aria-pressed="!archive" @click="archive && router.push(link(section,false))">当前资料库</button>
        </div>
        <span v-else class="scope-label">全局工具</span>
        <span class="workspace-snapshot" :title="usingAtlas ? '重庆市 38 区县 · 固定成果' : '本机资料状态'">{{ snapshot }}</span>
        <ThemeSwitcher />
        <div class="workspace-actions">
          <CommandPalette />
          <ServiceStatus />
          <button class="account-button" aria-label="账户信息" :title="session.username || '账户信息'" @click="account=true">
            <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>
          </button>
          <UiButton aria-label="退出登录" :loading="signingOut" @click="$emit('logout')">退出</UiButton>
        </div>
      </header>
      <UiDialog v-model="account" title="登录与会话">
        <p>当前账户　{{ session.username }}</p>
        <p v-if="account"><a class="account-admin" href="/admin/auth/user/" target="_blank" rel="noopener">账户管理 ↗</a>　需具备 Django 用户管理权限。</p>
        <p>重庆图集使用固定快照 3。本机资料库可导入、复算、审批和发布数据。</p>
        <p>图集草稿和批注可保存到当前账户。图集对话仅在本次页面内保留，切换来源前请下载。</p>
        <UiButton :loading="signingOut" @click="$emit('logout')">结束当前会话</UiButton>
      </UiDialog>
      <p v-if="logoutProblem" class="workspace-logout-problem" role="alert">{{ logoutProblem }}</p>
      <main id="workspace-content" ref="main" class="workspace-content" tabindex="-1"><ToastHost /><slot /></main>
    </div>
    <RouterLink v-if="hasAssistant && section !== '/assistant' && !utility && !(archive && (section==='/map' || section==='/'))" :to="link('/assistant')" class="workspace-ai-entry" aria-label="打开 渝见 AI">
      <svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M12 2v5m0 10v5M2 12h5m10 0h5M5 5l3 3m8 8 3 3M5 19l3-3m8-8 3-3"/><circle cx="12" cy="12" r="4"/></svg>
      <span>渝见 AI</span>
    </RouterLink>
    <dialog id="workspace-nav-drawer" ref="drawer" class="workspace-drawer" aria-label="研究导航" @close="drawerOpen = false" @click.self="toggleNav(false)">
      <div class="workspace-drawer-inner">
        <UiButton class="workspace-drawer-close" aria-label="关闭研究导航" autofocus @click="toggleNav(false)"><span aria-hidden="true">×</span></UiButton>
        <WorkspaceNav v-if="drawerOpen" @navigate="navigate" />
      </div>
    </dialog>
  </div>
</template>
