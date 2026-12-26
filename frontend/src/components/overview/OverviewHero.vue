<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useCatalogHeadStore } from '../../stores/catalogHead'
import { useThemeStore } from '../../stores/theme'
import { selectionQuery, useSelectionStore } from '../../stores/selection'
import type { Run } from '../../api/analysis'

const props = withDefaults(defineProps<{
  archive?:boolean
  published?:Run[]
  pending?:boolean
  failed?:boolean
}>(), { published:()=>[] })
const route = useRoute()
const catalog = useCatalogHeadStore()
const theme = useThemeStore()
const selection = useSelectionStore()
const style = computed(()=> theme.active.dark ? 'night' : theme.selected==='mountain-mist' ? 'paper' : 'jade')
function atlas(page:number) {
  return {
    path:page===20?'/map':'/assistant',
    query:{ ...(props.archive ? route.query : {}), source:'archive', page:String(page), view:'3d' },
  }
}
function credits(){ window.landAtlas?.credits() }
</script>

<template>
  <section class="panorama" :class="style" aria-label="山城地研">
    <div class="sky"></div>
    <div class="heroBody"><div class="brand">◉　CHONGQING　 /　 LAND ATLAS</div>
    <h2>山城地研</h2>
    <strong>重庆市建设用地扩张与集约利用评价</strong>
    <p v-if="archive">2017 — 2023　·　重庆市 38 个区县　·　固定快照 #3</p>
    <p v-else-if="catalog.head">当前资料库　/　快照 #{{catalog.head.snapshot_id}}　·　修订 {{catalog.head.revision}}
      <span v-if="pending">　读取中…</span><span v-else-if="failed">　成果读取失败</span>
      <span v-else-if="!published.length">　暂无已发布运行</span></p>
    <p v-else>{{ catalog.problem || '正在核对资料版本…' }}</p>
    <div class="portals">
      <RouterLink class="primary portal" :to="archive ? atlas(20) : published.length ? {path:'/map',query:selectionQuery(selection.state)} : atlas(20)">
        {{ archive || published.length ? '探索三维地图' : '浏览重庆三维图集' }}　↗
      </RouterLink>
      <RouterLink :to="archive || !published.length ? atlas(27) : '/assistant'">{{ archive ? '问问渝见 AI' : published.length ? 'AI 研究助手' : '渝见 · 图集问答' }}</RouterLink>
      <RouterLink to="/data">导入资料</RouterLink>
    </div>
    </div>
    <button v-if="archive" class="credit" @click="credits">影像与开源组件 · {{ style==='night'?'Maple Doctor':'夏枫水月' }}</button>
    <a v-else class="credit" :href="style==='night'?'https://commons.wikimedia.org/wiki/File:Chongqing_Skyline_At_Night.png':'https://commons.wikimedia.org/wiki/File:重庆市渝中区半岛.jpg'" target="_blank" rel="noopener">
      {{ style==='night'?'千厮门夜景 · Maple Doctor':'渝中半岛 · 夏枫水月' }} · CC BY-SA 4.0
    </a>
  </section>
</template>

<style scoped>
.portals{display:flex;gap:.72rem;flex-wrap:wrap}
.credit{cursor:pointer}
.panorama{position:relative;z-index:0;isolation:isolate;overflow:hidden;padding:clamp(1.45rem,3vw,3.2rem);padding-bottom:3.1rem;border-radius:21px;background:#083634;color:white;box-shadow:0 15px 40px #00172220}
.sky,.sky:after{content:'';position:absolute;inset:0}
.sky{z-index:-1;background:linear-gradient(92deg,#063639 2%,#063639ee 28%,#06363922 82%),url(/atlas/peninsula.jpg) center 53%/cover}
.night .sky{background:radial-gradient(ellipse at 10% 0,#683aba44,transparent 60%),linear-gradient(92deg,#08102c 5%,#0b1332df 30%,#07082420 82%),url(/atlas/skyline.png) center 57%/cover}
.paper .sky{background-image:linear-gradient(90deg,#15264f 8%,#1f3369d9 38%,transparent 87%),url(/atlas/peninsula.jpg)}
.sky:after{background:url(/atlas/contours.svg) 0 50%/cover;opacity:.12;mask-image:linear-gradient(90deg,black,transparent 67%)}
.brand{font:600 .78rem/1.6 var(--font-mono);letter-spacing:.16em;color:#cefff3}
h2{margin:.75rem 0 .55rem;font-size:clamp(2.55rem,4.4vw,4.7rem);line-height:1.14;letter-spacing:.06em;color:white}
.panorama strong{letter-spacing:.06em;font-size:clamp(1rem,1.5vw,1.42rem)}
.panorama p{font-size:.89rem;margin:.84rem 0 1.35rem;color:#edffff}
.portals a,.credit{color:white;font-weight:600;font-size:.9rem;text-decoration:none;padding:.78rem 1rem;border:1px solid #ffffff77;background:#0a203dbb;border-radius:10px}
.portals .primary{background:linear-gradient(105deg,#98ffe0,#66dcff);color:#06243d;border-color:transparent}
.portals a:hover{box-shadow:0 0 22px #60ffee66}
.credit{position:absolute;right:12px;bottom:10px;font-size:.69rem;padding:.3rem .6rem;background:#03132bd6;border:0}
@media(max-width:60rem){.sky:after{opacity:.55;background:#071b32;mask-image:none}.panorama{padding-inline:1.15rem}.portals a{padding:.68rem;font-size:.8rem}}
</style>
