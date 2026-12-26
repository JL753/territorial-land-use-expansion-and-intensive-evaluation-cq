<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { components } from '../../api/schema'
import { requestJson } from '../../api/http'
import { loadAtlas, type AtlasBridge } from './engine'
import { useThemeStore } from '../../stores/theme'

const emit = defineEmits<{ logout: [] }>()
const route = useRoute()
const router = useRouter()
const theme = useThemeStore()
const host = ref<HTMLElement>()
const ready = ref(false)
const problem = ref('')
const query = computed(() => route.fullPath.split('?')[1]?.split('#')[0] || '')
const palettes = ['forest','cyber','mountain-mist'] as const
const requests = new AbortController()
let disposed = false
let restoring = false
let pending = ''

const bridge: AtlasBridge = {
  navigate(path) { void router.push(path) },
  setStyle(index) { theme.apply(palettes[index] ?? 'cyber') },
  logout() { emit('logout') },
  async health() {
    const status = await requestJson<components['schemas']['WorkbenchHealth']>('/health', { signal: requests.signal })
    const workers = { unseen:'尚未收到心跳', recent:'有近期心跳', stale:'心跳过期', unknown:'无法读取心跳' }
    return [
      status.database_available ? '可读取' : '不可用',
      status.catalog ? '快照 #' + status.catalog.snapshot_id + ' · 修订 ' + status.catalog.revision : '目录不可用',
      workers[status.worker.state],
    ]
  },
  sync(params) {
    if (disposed || restoring || route.path !== '/') return
    const next = params.toString()
    if (next === query.value || next === pending) return
    // Keep page transitions in history. Scrubbing years and the swipe divider replaces only this entry.
    const changePage = params.get('page') !== (route.query.page ?? '0')
    pending = next
    const target = { path:'/', query:Object.fromEntries(params) }
    void (changePage ? router.push(target) : router.replace(target)).finally(() => {
      if (pending === next) pending = ''
    })
  },
}
function show() {
  if (!ready.value || disposed || route.query.source === 'live') return
  const preset = ['jade','night','paper'].indexOf(String(route.query.style))
  const palette = preset >= 0 ? preset : theme.active.dark ? 1 : theme.selected === 'mountain-mist' ? 2 : 0
  if (preset >= 0) bridge.setStyle(preset)
  restoring = true
  try { window.landAtlas?.show(query.value, palette) }
  finally { restoring = false }
}
watch(query, value => { if (!pending || value !== pending) show() })
async function start() {
  problem.value = ''
  try {
    const { engine, css } = await loadAtlas()
    if (!host.value || disposed) return
    const root = host.value.shadowRoot ?? host.value.attachShadow({mode:'open'})
    const style = document.createElement('style')
    style.textContent = css
    const panel = document.createElement('div')
    panel.className = 'atlas-host'
    panel.innerHTML = '<div id="root"></div><dialog id="modal"></dialog>'
    root.replaceChildren(style,panel)
    engine.mount(root,bridge)
    ready.value = true
    show()
  } catch(error) { problem.value = error instanceof Error ? error.message : '图集载入失败。' }
}
onMounted(start)
onBeforeUnmount(() => {
  disposed = true
  requests.abort()
  if (ready.value) window.landAtlas?.dispose()
})
</script>

<template>
  <section aria-label="重庆实证图集">
    <p v-if="problem" class="loading" role="alert">{{ problem }}
      <button @click="start">重新载入</button> · <RouterLink to="/?source=live">进入当前资料库</RouterLink>
    </p>
    <p v-else-if="!ready" class="loading" role="status">正在载入重庆区县数据和地形…</p>
    <div ref="host"></div>
  </section>
</template>
<style scoped>
.loading{padding:2rem;text-align:center;color:var(--text-body)}
</style>
