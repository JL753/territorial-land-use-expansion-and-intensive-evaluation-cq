<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useCatalogHeadStore } from '../stores/catalogHead'
import FirstRunGuide from '../components/library/FirstRunGuide.vue'

const router = useRouter()
const catalog = useCatalogHeadStore()
function startImport() { void router.push('/data') }
import GeoScene from '../components/map/GeoScene.vue'
import OverviewSummary from '../components/overview/OverviewSummary.vue'
import ResearchReadiness from '../components/overview/ResearchReadiness.vue'
import PageHeading from '../components/ui/PageHeading.vue'
</script>

<template>
  <div class="overview-workspace">
    <PageHeading kicker="山城地研 · CHONGQING LAND INTELLIGENCE / 00" title="研究总览" description="以重庆市区县为核心研究单元，围绕建设用地扩张、集约利用和空间关联开展多年度实证分析。">
      <template #actions>
        <a class="atlas-link" href="/atlas/index.html" target="_blank" rel="noopener">
          星夜指挥台 · 2017–2023 研究快照 <span aria-hidden="true">↗</span>
        </a>
      </template>
    </PageHeading>
    <section class="research-scope" aria-label="毕业设计研究范围">
      <div><span>研究区域</span><strong>重庆市</strong><small>区县尺度 · 多年度序列</small></div>
      <div><span>核心研究一</span><strong>建设用地扩张</strong><small>规模 / 速度 / 转移 / 空间格局</small></div>
      <div><span>核心研究二</span><strong>集约利用评价</strong><small>多指标 · 熵权 TOPSIS · 相关性诊断</small></div>
      <p>研究设计范围说明，不代表对应年度资料已全部入库；首页统计只读取当前快照中的真实数据与已发布运行。</p>
    </section>
    <FirstRunGuide v-if="catalog.head?.revision === 0" @start="startImport" />
    <OverviewSummary />
    <ResearchReadiness />
    <GeoScene overview />
  </div>
</template>

<style scoped>
.atlas-link { padding: .7rem 1rem; border-radius: var(--radius-lg); color: #fff; background: linear-gradient(110deg, #075861, #26356b 65%, #473881); text-decoration: none; font-weight: 650; font-size: .87rem; }
.atlas-link:hover { text-decoration: underline; text-underline-offset: .2em; }
.atlas-link:focus-visible { outline: 3px solid var(--brand-500); outline-offset: 3px; }
.overview-workspace { display: grid; gap: var(--space-md); }
.research-scope { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .65rem; padding: .8rem; border: 1px solid var(--line); border-radius: var(--radius-lg); background: var(--surface-card); }
.research-scope div { display: grid; gap: .2rem; padding: .35rem .65rem; border-inline-start: 2px solid var(--brand-500); }
.research-scope span { color: var(--text-muted); font-size: .72rem; }
.research-scope strong { color: var(--text-heading); font-size: 1rem; }
.research-scope small { color: var(--text-muted); font-size: .75rem; }
.research-scope p { grid-column: 1 / -1; margin: 0; color: var(--text-muted); font-size: .72rem; }
@media (max-width: 48rem) { .research-scope { grid-template-columns: 1fr; } }
</style>
