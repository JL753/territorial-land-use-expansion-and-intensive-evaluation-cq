<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { analysisApi } from '../../api/analysis'
import { catalogPage, libraryApi } from '../../api/library'
import { useCatalogHeadStore } from '../../stores/catalogHead'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import UiButton from '../ui/UiButton.vue'
import FirstRunGuide from '../library/FirstRunGuide.vue'

type FlowState = 'ready' | 'warning' | 'pending' | 'loading' | 'error' | 'unknown'

const catalog = useCatalogHeadStore()
const router = useRouter()
function startImport() { void router.push('/data') }
const panel = useAnalysisQuery((signal) => catalog.head
  ? catalogPage('panel', { snapshot_id: catalog.head.snapshot_id }, signal) : null)
const runs = useAnalysisQuery((signal) => catalog.head
  ? analysisApi.list({ status: 'succeeded', snapshot_id: catalog.head.snapshot_id }, signal) : null)
const conflicts = useAnalysisQuery((signal) => catalog.head ? libraryApi.conflicts(1, signal) : null)
const queries = [panel, runs, conflicts]
const number = new Intl.NumberFormat('zh-CN')
const coverage = computed(() => panel.data.value?.snapshot_id === catalog.head?.snapshot_id
  ? panel.data.value?.coverage : undefined)
const years = computed(() => Array.isArray(coverage.value?.years) ? coverage.value.years : [])
const conflictCount = computed(() => {
  const record = conflicts.data.value
  return record && record.snapshot_id === catalog.head?.snapshot_id && record.revision === catalog.head?.revision
    ? record.count : undefined
})

function countLabel(value: number | number[] | undefined, unit: string, empty: string, absent = '未读取') {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0) return absent
  return value === 0 ? empty : `${number.format(value)} ${unit}`
}

const tiles = computed(() => [
  { id: 'coverage', label: '统计面板 · 县级覆盖', value: countLabel(coverage.value?.regions, '县', '缺件'),
    detail: years.value.length ? `已入库年份：${years.value.join('、')}` : '只计已入库面板，不代表全国覆盖。', path: '/data', link: '查看资料目录', query: panel },
  { id: 'reports', label: '本快照 · 已发布运行', value: countLabel(runs.data.value?.count, '项', '暂无成果'),
    detail: '仅统计本账号在该快照发布的运行。', path: '/reports', link: '查看成果报告', query: runs },
  { id: 'conflicts', label: '资料库 · 待核对组', value: countLabel(conflictCount.value, '组', '无待核对', conflicts.data.value ? '修订已变化' : '未读取'),
    detail: '包含待核对但不适用于本修订的竞值。', path: '/data', link: '前往数据中心', query: conflicts },
])

const workflow = computed(() => {
  const snapshot = catalog.head
  const regionCount = coverage.value?.regions
  const hasPanel = panel.data.value?.snapshot_id === snapshot?.snapshot_id
    && typeof regionCount === 'number' && regionCount > 0
  const runCount = runs.data.value?.count
  const archiveState: FlowState = catalog.problem ? 'error' : !snapshot ? 'loading' : snapshot.revision === 0 ? 'pending' : 'ready'
  const qualityState: FlowState = !snapshot ? 'pending'
    : conflicts.loading.value ? 'loading'
      : conflicts.problem.value ? 'error'
        : conflictCount.value === undefined ? 'unknown'
          : conflictCount.value > 0 ? 'warning'
            : hasPanel ? 'ready' : 'pending'
  const analysisState: FlowState = !snapshot ? 'pending'
    : runs.loading.value ? 'loading'
      : runs.problem.value ? 'error'
        : typeof runCount === 'number' && runCount > 0 ? 'ready' : 'pending'
  const stateLabels: Record<FlowState, string> = {
    ready: '已就绪', warning: '待处理', pending: '待开始', loading: '读取中', error: '读取失败', unknown: '待核实',
  }
  const qualityDetail = !snapshot ? '先建立可读取的活动资料快照。'
    : conflicts.loading.value ? '正在读取当前目录修订的冲突核对状态。'
      : conflicts.problem.value ? '核对状态读取失败，请重试数据中心。'
        : conflictCount.value === undefined ? '冲突计数与当前修订不一致，暂不沿用旧结果。'
          : conflictCount.value > 0 ? `当前修订有 ${number.format(conflictCount.value)} 组待核对竞值。`
            : hasPanel ? `无待核对组 · 统计面板覆盖 ${number.format(typeof regionCount === 'number' ? regionCount : 0)} 县。`
              : '当前快照尚无可用县级统计面板。'
  const analysisDetail = runs.loading.value ? '正在读取当前快照的已发布运行。'
    : runs.problem.value ? '运行目录读取失败，请稍后重试。'
      : typeof runCount === 'number' && runCount > 0 ? `当前快照已有 ${number.format(runCount)} 项已发布运行。`
        : '当前快照暂无已发布运行，可在输入齐备后启动分析。'
  return [
    { id: 'archive', title: '资料归档', state: archiveState, label: stateLabels[archiveState],
      detail: snapshot ? snapshot.revision === 0 ? `活动快照 #${snapshot.snapshot_id} 是初始空快照，请先导入真实资料。` : `活动快照 #${snapshot.snapshot_id} · 修订 ${snapshot.revision}。` : catalog.problem || '正在读取活动资料快照。',
      path: '/data', action: '管理资料' },
    { id: 'quality', title: '数据核验', state: qualityState, label: stateLabels[qualityState],
      detail: qualityDetail, path: '/data', action: '核对数据' },
    { id: 'analysis', title: '专题分析', state: analysisState, label: stateLabels[analysisState],
      detail: analysisDetail, path: '/analysis', action: '进入分析' },
    { id: 'report', title: '成果报告', state: analysisState, label: stateLabels[analysisState],
      detail: analysisState === 'ready' ? '已发布运行可在报告中心检索、复核来源并导出。'
        : analysisState === 'error' ? '运行目录暂不可用，报告状态尚未核实。'
          : analysisState === 'loading' ? '正在核对报告目录。' : '完成分析并发布运行后，可查看固定版本成果。',
      path: '/reports', action: '查看报告' },
  ]
})
const canRefresh = computed(() => catalog.problem || queries.some((query) => query.problem.value)
  || Boolean(conflicts.data.value && conflictCount.value === undefined))

async function refresh() {
  if (await catalog.refresh()) for (const query of queries) query.reload()
}
</script>

<template>
  <section aria-labelledby="overview-basis" class="overview-basis">
    <div class="basis-header">
      <h2 id="overview-basis">活动资料</h2>
      <span v-if="catalog.head" class="basis-snapshot">快照 #{{ catalog.head.snapshot_id }} · 修订 {{ catalog.head.revision }}</span>
      <span v-else role="status">{{ catalog.problem ? '目录不可用' : '尚未读取目录' }}</span>
      <UiButton v-if="canRefresh" @click="refresh">刷新资料状态</UiButton>
    </div>
    <dl class="basis-grid" aria-label="快照资料与成果状态">
      <div v-for="tile in tiles" :key="tile.id" class="basis-tile" :data-overview="tile.id">
        <dt>{{ tile.label }}</dt>
        <dd class="basis-value">{{ tile.query.loading.value ? '读取中…' : tile.query.problem.value ? '读取失败' : tile.value }}</dd>
        <dd class="basis-detail">{{ tile.detail }}</dd>
        <dd><RouterLink :to="tile.id === 'coverage' ? { path: '/data', query: { section: 'catalog' } } : tile.id === 'conflicts' ? { path: '/data', query: { section: 'conflicts' } } : tile.path">{{ tile.link }} <span aria-hidden="true">↗</span></RouterLink></dd>
      </div>
    </dl>

    <FirstRunGuide v-if="catalog.head?.revision === 0" @start="startImport" />

    <section class="research-flow" aria-labelledby="research-flow-title">
      <header class="flow-heading">
        <div>
          <p class="flow-kicker">RESEARCH PIPELINE / LIVE STATE</p>
          <h3 id="research-flow-title">研究链路</h3>
          <p>按当前活动快照展示资料、核验、分析与报告状态；不以动画进度代替真实任务状态。</p>
        </div>
        <span class="flow-context">{{ catalog.head ? `快照 #${catalog.head.snapshot_id}` : '尚未绑定快照' }}</span>
      </header>
      <ol class="flow-grid" aria-label="研究流程状态">
        <li v-for="(step, index) in workflow" :key="step.id" class="flow-step" :data-workflow="step.id" :data-state="step.state">
          <div class="flow-step-top">
            <span class="flow-index">0{{ index + 1 }}</span>
            <span class="flow-status"><i aria-hidden="true"></i>{{ step.label }}</span>
          </div>
          <h4>{{ step.title }}</h4>
          <p>{{ step.detail }}</p>
          <RouterLink :to="step.id === 'quality' ? { path: '/data', query: { section: 'conflicts' } } : step.path">{{ step.action }} <span aria-hidden="true">↗</span></RouterLink>
        </li>
      </ol>
    </section>
  </section>
</template>

<style scoped>
.overview-basis { display: grid; gap: .65rem; }
.basis-header { display: flex; align-items: center; flex-wrap: wrap; gap: .4rem .8rem; color: var(--text-muted); }
.basis-header h2 { font-size: 1rem; color: var(--text-heading); margin: 0; }
.basis-snapshot { font: .78rem var(--font-mono); }
.basis-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-sm); margin: 0; }
.basis-tile { min-width: 0; display: grid; align-content: start; gap: .35rem; padding: .8rem 1rem; background: var(--surface-card); border: 1px solid var(--line); border-radius: var(--radius-md); box-shadow: var(--shadow-card); }
.basis-tile dt, .basis-tile dd { margin: 0; }
.basis-tile dt { font-size: .8rem; font-weight: 650; color: var(--text-muted); }
.basis-value { font-size: clamp(1.2rem, 2.4vw, 1.7rem); font-weight: 750; color: var(--text-heading); font-variant-numeric: tabular-nums; }
.basis-detail, .basis-tile a { font-size: .82rem; }
.basis-detail { color: var(--text-muted); overflow-wrap: anywhere; }

.research-flow { display: grid; gap: .7rem; padding: .9rem; border: 1px solid var(--line); border-radius: var(--radius-lg); background: color-mix(in srgb, var(--surface-card) 92%, var(--surface-inset)); }
.flow-heading { display: flex; justify-content: space-between; align-items: end; flex-wrap: wrap; gap: .5rem 1rem; }
.flow-kicker { margin: 0 0 .2rem; color: var(--text-brand); font: 650 .65rem/1.4 var(--font-mono); letter-spacing: .13em; }
.flow-heading h3 { margin: 0; color: var(--text-heading); font-size: 1rem; }
.flow-heading p:not(.flow-kicker) { margin: .25rem 0 0; color: var(--text-muted); font-size: .76rem; line-height: 1.5; }
.flow-context { padding: .28rem .48rem; border: 1px solid var(--line); border-radius: 999px; color: var(--text-brand); background: var(--surface-card); font: .7rem var(--font-mono); }
.flow-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .55rem; margin: 0; padding: 0; list-style: none; }
.flow-step { position: relative; display: grid; align-content: start; gap: .4rem; min-width: 0; padding: .72rem; border: 1px solid var(--line); border-radius: var(--radius-md); background: var(--surface-card); transition: border-color var(--motion-fast), transform var(--motion-fast), box-shadow var(--motion-fast); }
.flow-step:hover { transform: translateY(-2px); border-color: color-mix(in srgb, var(--brand-500) 55%, var(--line)); box-shadow: var(--shadow-card); }
.flow-step-top { display: flex; align-items: center; justify-content: space-between; gap: .35rem; }
.flow-index { color: var(--text-muted); font: 700 .68rem var(--font-mono); }
.flow-status { display: inline-flex; align-items: center; gap: .3rem; color: var(--text-muted); font-size: .68rem; white-space: nowrap; }
.flow-status i { width: .42rem; height: .42rem; border-radius: 50%; background: var(--line-strong); }
.flow-step h4 { margin: .05rem 0 0; color: var(--text-heading); font-size: .88rem; }
.flow-step p { min-height: 3.1em; margin: 0; color: var(--text-muted); font-size: .74rem; line-height: 1.5; overflow-wrap: anywhere; }
.flow-step a { width: fit-content; color: var(--text-brand); font-size: .75rem; font-weight: 650; text-decoration: none; }
.flow-step a:hover { text-decoration: underline; text-underline-offset: .18em; }
.flow-step[data-state='ready'] .flow-status { color: var(--positive); }
.flow-step[data-state='ready'] .flow-status i { background: var(--positive); box-shadow: 0 0 0 3px var(--positive-surface); }
.flow-step[data-state='warning'] { border-color: color-mix(in srgb, var(--warning) 45%, var(--line)); }
.flow-step[data-state='warning'] .flow-status { color: var(--warning); }
.flow-step[data-state='warning'] .flow-status i { background: var(--warning); }
.flow-step[data-state='error'] .flow-status, .flow-step[data-state='unknown'] .flow-status { color: var(--warning); }
.flow-step[data-state='error'] .flow-status i, .flow-step[data-state='unknown'] .flow-status i { background: var(--warning); }
.flow-step[data-state='loading'] .flow-status i { background: var(--brand-500); animation: flow-pulse 1.6s ease-in-out infinite; }
@keyframes flow-pulse { 50% { opacity: .35; box-shadow: 0 0 0 4px var(--brand-100); } }

@media (max-width: 65rem) { .flow-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 40rem) { .basis-grid, .flow-grid { grid-template-columns: minmax(0, 1fr); } .flow-step p { min-height: 0; } }
@media (prefers-reduced-motion: reduce) { .flow-step { transition: none; } .flow-step:hover { transform: none; } .flow-step[data-state='loading'] .flow-status i { animation: none; } }
</style>
