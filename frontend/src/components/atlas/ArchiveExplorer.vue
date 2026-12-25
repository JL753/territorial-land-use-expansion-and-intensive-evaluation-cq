<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { loadAtlas, type AtlasBridge } from './engine'
import { useThemeStore } from '../../stores/theme'

const route = useRoute()
const router = useRouter()
const theme = useThemeStore()
const host = ref<HTMLElement>()
const ready = ref(false)
const problem = ref('')
const palette = computed(() => theme.active.dark ? 1 : theme.selected === 'mountain-mist' ? 2 : 0)
const routes = [[0, '总览'], [20, '三维地图'], [21, '双期卷帘'], [11, '扩张'], [12, '集约评价'],
  [14, '两源对照'], [27, '渝见问答'], [25, '归档报告'], [34, '全部功能']] as const
const active = computed(() => Number(route.query.page ?? '0'))
const query = computed(() => new URLSearchParams(route.fullPath.split('?')[1]?.split('#')[0] || '').toString())
let updating = ''
let disposed = false
const bridge: AtlasBridge = {
  navigate(path) { void router.push(path) },
  setStyle(index) { theme.apply(['forest','cyber','mountain-mist'][index] || 'cyber') },
  sync(params) {
    if (disposed || route.path !== '/') return
    params.set('source','archive')
    if (query.value === params.toString() || !Number(params.get('page')) && !route.query.page) return
    updating = params.toString()
    void router.replace({ path:'/', query:Object.fromEntries(params) })
  },
}
function show() { if (ready.value) window.landAtlas?.show(query.value, palette.value) }
function openSearch() { window.landAtlas?.search() }
function openTab(n:number) {
  const next = { ...route.query,compare:undefined, source:'archive', page:String(n) }
  if (n === 20) Object.assign(next,{view:'3d'})
  void router.push({path:'/', query:next})
}
watch(query, value => {
  if (value !== updating) show()
  updating = ''
})
watch(palette, show)
async function start() {
  problem.value = ''
  try {
    const { engine,css } = await loadAtlas()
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
onBeforeUnmount(() => { disposed = true; if (ready.value) window.landAtlas?.dispose() })
</script>
<template>
  <section class="archive" aria-label="重庆实证归档">
    <div class="archive-tabs" aria-label="实证专题">
      <button v-for="[n,label] in routes" :key="n" :aria-pressed="active===n" @click="openTab(n)">{{ label }}</button>
      <button :disabled="!ready" @click="openSearch">搜索区县</button>
    </div>
    <p v-if="problem" role="alert">{{ problem }} <button @click="start">重新载入</button></p>
    <p v-else-if="!ready" role="status">正在载入重庆区县数据和地形…</p>
    <div ref="host"></div>
  </section>
</template>
<style scoped>
.archive{container:archive / inline-size;min-width:0}
.archive-tabs{display:flex;gap:.32rem;overflow-x:auto;scrollbar-width:thin;padding:3px 1px .7rem}
button{white-space:nowrap;cursor:pointer;font:inherit;font-size:.85rem;color:var(--text-body);border-radius:9px;padding:.48rem .72rem;border:1px solid var(--line);background:var(--surface-card)}
button[aria-pressed=true],button:hover{color:var(--text-on-brand);background:var(--brand-500)}
</style>
