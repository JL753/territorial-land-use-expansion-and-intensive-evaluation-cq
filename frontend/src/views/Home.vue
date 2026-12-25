<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useCatalogHeadStore } from '../stores/catalogHead'
import { useThemeStore } from '../stores/theme'
import { selectionQuery, useSelectionStore } from '../stores/selection'
import FirstRunGuide from '../components/library/FirstRunGuide.vue'
import OverviewSummary from '../components/overview/OverviewSummary.vue'
import ResearchReadiness from '../components/overview/ResearchReadiness.vue'
import ArchiveExplorer from '../components/atlas/ArchiveExplorer.vue'
import RunFocus from '../components/atlas/RunFocus.vue'
import type { Run } from '../api/analysis'

const router = useRouter()
const route = useRoute()
const catalog = useCatalogHeadStore()
const theme = useThemeStore()
const selection = useSelectionStore()
const chosen = ref<number>()
const archive = computed(() => route.query.source === 'archive' || typeof route.query.page === 'string')
const book = computed(() => theme.selected === 'mountain-mist')
const style = computed(() => theme.active.dark ? 'night' : book.value ? 'paper' : 'jade')
const palettes = {night:'cyber', jade:'forest', paper:'mountain-mist'} as const
function preset(key: keyof typeof palettes) {
  theme.apply(palettes[key])
  if (route.query.style) void router.replace({query:{...route.query,style:key}})
}
watch(() => route.query.style, key => {
  if (key === 'night' || key === 'jade' || key === 'paper') theme.apply(palettes[key])
}, {immediate:true})
watch(() => catalog.head?.snapshot_id, () => { chosen.value = undefined })
function pick(list: Run[]) {
  return list.find(run => run.run_id === (chosen.value ?? (selection.snapshotId === catalog.head?.snapshot_id ? selection.runId : undefined))) ??
    list.find(run => run.kind === 'expansion' && run.available_years.length > 1) ?? list[0]
}
function startImport() { void router.push('/data') }
</script>
<template>
  <div class="overview-workspace">
    <div class="command-row">
      <h1>研究总览</h1>
      <div class="toggle" aria-label="选择研究范围">
        <RouterLink to="/" :class="{current:!archive}" :aria-current-value="archive?'false':'page'">当前资料库</RouterLink>
        <RouterLink to="/?source=archive" :class="{current:archive}" :aria-current-value="archive?'page':'false'">重庆实证图集</RouterLink>
      </div>
      <div class="toggle palettes" aria-label="地图视觉主题">
        <button v-for="(label,k) in {jade:'山水图志',night:'星夜指挥台',paper:'实证研究室'}"
          :key="k" :aria-pressed="style===k" @click="preset(k)">{{ label }}</button>
      </div>
    </div>
    <template v-if="archive">
      <div class="source-note">重庆市 38 个区县　·　2017–2023 年固定研究归档　·　当前库的导入与重算不会改写归档。
        <RouterLink to="/">返回当前库</RouterLink>
      </div>
      <ArchiveExplorer />
    </template>
    <template v-else>
      <OverviewSummary v-slot="{published, pending, failed}">
        <section class="panorama" :class="style" aria-label="山城地研">
          <div class="sky"></div>
          <div class="brand">◉　CHONGQING　 /　 LAND ATLAS</div>
          <h2>山城地研</h2>
          <strong>重庆市建设用地扩张与集约利用评价</strong>
          <p v-if="catalog.head">当前资料库　/　快照 #{{catalog.head.snapshot_id}}　·　修订 {{catalog.head.revision}}
            <span v-if="pending">　读取中…</span><span v-else-if="failed">　成果读取失败</span>
            <span v-else-if="!published.length">　暂无已发布运行</span></p>
          <p v-else>{{ catalog.problem || '正在核对资料版本…' }}</p>
          <div class="portals">
            <RouterLink class="primary" :to="published.length?{path:'/map',query:selectionQuery(selection.state)}:'/?source=archive&page=20&view=3d'">{{ published.length?'探索三维地图':'浏览重庆三维图集' }}　↗</RouterLink>
            <RouterLink :to="published.length?'/assistant':'/?source=archive&page=27'">✧　{{ published.length?'问问渝见':'渝见 · 归档问答' }}</RouterLink>
            <RouterLink to="/data">导入资料</RouterLink>
          </div>
          <a class="credit" :href="style==='night'?'https://commons.wikimedia.org/wiki/File:Chongqing_Skyline_At_Night.png':'https://commons.wikimedia.org/wiki/File:重庆市渝中区半岛.jpg'" target="_blank" rel="noopener">
            {{ style==='night'?'千厮门夜景 · Maple Doctor':'渝中半岛 · 夏枫水月' }} · CC BY-SA 4.0
          </a>
        </section>
        <div v-if="published.length" class="run-picker">
          <label>查看已发布运行
            <select :value="pick(published)?.run_id" @change="chosen=Number(($event.target as HTMLSelectElement).value)">
              <option v-for="r of published" :key="r.run_id" :value="r.run_id">#{{r.run_id}}　{{r.title}}</option>
            </select>
          </label>
          <RouterLink :to="{path:'/reports',query:{snapshot_id:catalog.head?.snapshot_id}}">全部成果 ↗</RouterLink>
        </div>
        <RunFocus v-for="r of (pick(published)?[pick(published)!]:[])" :key="r.run_id" :run="r" />
        <div v-if="catalog.head?.revision===0" class="source-note">当前资料库为空。三维图集和归档问答使用独立的重庆实证成果，导入并发布数据后可查询自己的运行。</div>
        <FirstRunGuide v-if="catalog.head?.revision===0" @start="startImport" />
      </OverviewSummary>
      <ResearchReadiness />
    </template>
  </div>
</template>
<style scoped>
.overview-workspace{display:grid;gap:1rem;grid-template-columns:minmax(0,1fr)}
.command-row,.run-picker,.run-picker label,.portals,.toggle{display:flex;align-items:center;gap:.72rem;flex-wrap:wrap}
h1{margin:0;color:var(--text-heading);font-size:1.25rem}
.toggle{gap:.18rem;border:1px solid var(--line);background:var(--surface-card);padding:3px;border-radius:12px;max-width:100%}
.palettes,.run-picker a{margin-left:auto}
.toggle a,button,.run-picker select{background:transparent;color:var(--text-body);padding:.48rem .64rem;border:0;font:600 .82rem/1.25 var(--font-sans,sans-serif);border-radius:9px;cursor:pointer;text-decoration:none}
.toggle .current,.toggle [aria-pressed=true]{background:var(--brand-500);color:var(--text-on-brand)}
.source-note,.run-picker{font-size:.87rem;line-height:1.6;color:var(--text-muted)}
.source-note a,.run-picker a{color:var(--text-brand)}
.run-picker select{background:var(--surface-card);border:1px solid var(--line)}
.run-picker label,.run-picker select{max-width:100%}
.panorama{position:relative;z-index:0;isolation:isolate;overflow:hidden;padding:clamp(1.45rem,3vw,3.2rem);padding-bottom:3.1rem;border-radius:21px;background:#083634;color:white;box-shadow:0 15px 40px #00172220}
.sky,.sky:after{content:'';position:absolute;inset:0}
.sky{z-index:-1;background:linear-gradient(92deg,#063639 2%,#063639ee 28%,#06363922 82%),url(/atlas/peninsula.jpg) center 53%/cover}
.night .sky{background:radial-gradient(ellipse at 10% 0,#683aba44,transparent 60%),linear-gradient(92deg,#08102c 5%,#0b1332df 30%,#07082420 82%),url(/atlas/skyline.png) center 57%/cover}
.paper .sky{background-image:linear-gradient(90deg,#15264f 8%,#1f3369d9 38%,transparent 87%),url(/atlas/peninsula.jpg)}
.sky:after{background:url(/atlas/contours.svg) 0 50%/cover;opacity:.12;mask-image:linear-gradient(90deg,black,transparent 67%)}
.brand{font:600 .78rem/1.6 var(--font-mono);letter-spacing:.16em;color:#aeffed}
h2{margin:.75rem 0 .55rem;font-size:clamp(2.55rem,4.4vw,4.7rem);line-height:1.14;letter-spacing:.06em;color:white}
.panorama strong{letter-spacing:.06em;font-size:clamp(1rem,1.5vw,1.42rem)}
.panorama p{font-size:.89rem;margin:.84rem 0 1.35rem;color:#edffff}
.portals a,.credit{color:white;font-weight:600;font-size:.9rem;text-decoration:none;padding:.78rem 1rem;border:1px solid #ffffff77;background:#0a203dbb;border-radius:10px}
.portals .primary{background:linear-gradient(105deg,#98ffe0,#66dcff);color:#06243d;border-color:transparent}
.portals a:hover{box-shadow:0 0 22px #60ffee66}
.credit{position:absolute;right:12px;bottom:10px;font-size:.69rem;padding:.3rem .6rem;background:#03132bd6;border:0}
@media(max-width:60rem){.palettes{margin:0}.sky:after{opacity:.55;background:#071b32;mask-image:none}.panorama{padding-inline:1.15rem}.portals a{padding:.68rem;font-size:.8rem}}
</style>
