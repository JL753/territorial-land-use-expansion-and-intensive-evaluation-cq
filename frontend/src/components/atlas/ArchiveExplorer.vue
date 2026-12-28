<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { components } from '../../api/schema'
import { jsonPost, requestJson } from '../../api/http'
import { loadAtlas, type AtlasBridge, type ArchiveNote } from './engine'
import { featureIndex } from '../workspace/atlasIndex'
import { sectionOf } from '../workspace/navigation'
import { useWorkspace } from '../workspace/useWorkspace'
import { useThemeStore } from '../../stores/theme'

const { account, archive, page, style } = useWorkspace()
const route = useRoute()
const router = useRouter()
const theme = useThemeStore()
const host = ref<HTMLElement>()
const ready = ref(false)
const problem = ref('')
const query = computed(() => route.fullPath.split('?')[1]?.split('#')[0] || '')
const requests = new AbortController()
let disposed = false
let restoring = false
let pending = ''

const bridge: AtlasBridge = {
  features: featureIndex,
  explain(metric,year,weight,cloud) {
    return requestJson<{text:string}>('/agent/archive-explain',jsonPost({
      metric,year,weight,provider:cloud?'cloud':'ollama',share_scope:cloud?'approved-summary':'',
    },requests.signal))
  },
  note(run,body) {
    return requestJson<ArchiveNote>(`/agent/archive-notes/${run}`,
      body ? jsonPost(body) : {signal:requests.signal})
  },
  navigate(path) { void router.push(path) },
  account() { account.value = true },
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
    if (disposed || restoring || !archive.value) return
    const n = Number(params.get('page'))
    params.set('style', style.value)
    params.set('source','archive')
    const target = { path:sectionOf(n), query:Object.fromEntries(params) }
    const next = router.resolve(target).fullPath
    if (next === route.fullPath || next === pending) return
    const changePage = n !== page.value
    pending = next
    void (changePage ? router.push(target) : router.replace(target)).finally(() => {
      if (pending === next) pending = ''
    })
  },
}
function show() {
  if (!ready.value || disposed || !archive.value) return
  const params = new URLSearchParams(query.value)
  params.set('page',String(page.value))
  const palette = theme.active.dark ? 1 : theme.selected === 'mountain-mist' ? 2 : 0
  restoring = true
  try { window.landAtlas?.show(params.toString(),palette) }
  finally { restoring = false }
}
watch(() => route.fullPath, value => { if (value !== pending) show() })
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
    <div ref="host" data-atlas-host></div>
  </section>
</template>
<style scoped>
.loading{padding:2rem;text-align:center;color:var(--text-body)}
</style>
