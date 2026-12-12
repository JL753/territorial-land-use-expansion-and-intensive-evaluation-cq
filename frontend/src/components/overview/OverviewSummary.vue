<script setup lang="ts">
import { computed } from 'vue'
import { analysisApi } from '../../api/analysis'
import { catalogPage, libraryApi } from '../../api/library'
import { useCatalogHeadStore } from '../../stores/catalogHead'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import UiButton from '../ui/UiButton.vue'

const catalog = useCatalogHeadStore()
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
        <dd><RouterLink :to="tile.path">{{ tile.link }} <span aria-hidden="true">↗</span></RouterLink></dd>
      </div>
    </dl>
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
@media (max-width: 40rem) { .basis-grid { grid-template-columns: minmax(0, 1fr); } }
</style>
