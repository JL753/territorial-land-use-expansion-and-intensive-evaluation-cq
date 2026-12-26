<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter, type LocationQueryRaw } from 'vue-router'
import { useCatalogHeadStore } from '../stores/catalogHead'
import { analysisApi } from '../api/analysis'
import { useAnalysisQuery } from '../components/analysis/useAnalysisQuery'
import ReportRun from '../components/reports/ReportRun.vue'
import RunComparison from '../components/reports/RunComparison.vue'
import ReportSearch, { type ReportFilters } from '../components/reports/ReportSearch.vue'
import PageHeading from '../components/ui/PageHeading.vue'
import UiButton from '../components/ui/UiButton.vue'
import UiCard from '../components/ui/UiCard.vue'
import '../components/analysis/research.css'

const catalog = useCatalogHeadStore()
const route = useRoute()
const router = useRouter()
function positiveQuery(value: unknown, fallback: number | null = null): number | null {
  if (typeof value !== 'string' || !/^[1-9][0-9]*$/.test(value)) return fallback
  const parsed = Number(value)
  return Number.isSafeInteger(parsed) ? parsed : fallback
}
function readFilters(): ReportFilters {
  const query = route.query
  const kind = query.kind === 'expansion' || query.kind === 'intensive' || query.kind === 'association' ? query.kind : undefined
  const snapshot_id = positiveQuery(query.snapshot_id) ?? undefined
  const boundary_edition_id = positiveQuery(query.boundary_edition_id) ?? undefined
  const year = positiveQuery(query.year) ?? undefined
  const region_code = typeof query.region_code === 'string' && /^[0-9]{6}$/.test(query.region_code) ? query.region_code : undefined
  const method_version = typeof query.method_version === 'string' && query.method_version.length <= 64 ? query.method_version : undefined
  return { kind, snapshot_id, boundary_edition_id, year, region_code, method_version }
}
const filters = ref<ReportFilters>(readFilters())
const page = ref(positiveQuery(route.query.page, 1) ?? 1)
const selected = ref<number | null>(positiveQuery(route.query.run_id))
const compareA = ref<number | null>(positiveQuery(route.query.compare_a))
const compareB = ref<number | null>(positiveQuery(route.query.compare_b))
watch([
  () => route.query.kind, () => route.query.snapshot_id, () => route.query.boundary_edition_id,
  () => route.query.year, () => route.query.region_code, () => route.query.method_version, () => route.query.page,
], () => {
  filters.value = readFilters()
  page.value = positiveQuery(route.query.page, 1) ?? 1
})
watch(() => route.query.run_id, (value) => { selected.value = positiveQuery(value) })
watch(() => route.query.compare_a, (value) => { compareA.value = positiveQuery(value) })
watch(() => route.query.compare_b, (value) => { compareB.value = positiveQuery(value) })

function syncRoute(nextFilters: ReportFilters, nextPage: number, nextSelected: number | null,
  nextCompareA: number | null = compareA.value, nextCompareB: number | null = compareB.value) {
  const query: LocationQueryRaw = { ...route.query }
  for (const key of ['kind', 'snapshot_id', 'boundary_edition_id', 'year', 'region_code', 'method_version', 'page', 'run_id', 'compare_a', 'compare_b']) {
    delete query[key]
  }
  for (const [key, value] of Object.entries(nextFilters)) {
    if (value !== undefined && value !== '') query[key] = String(value)
  }
  if (nextPage > 1) query.page = String(nextPage)
  if (nextSelected !== null) query.run_id = String(nextSelected)
  if (nextCompareA !== null) query.compare_a = String(nextCompareA)
  if (nextCompareB !== null) query.compare_b = String(nextCompareB)
  void router.replace({ query, hash: route.hash })
}

const { data, loading, problem, reload } = useAnalysisQuery((signal) => analysisApi.list({
  ...filters.value, status: 'succeeded', page: page.value,
}, signal))
const reports = computed(() => data.value?.results.filter((run) => run.status === 'succeeded') ?? [])
function apply(next: ReportFilters) { syncRoute(next, 1, null) }
function changePage(next: number) { syncRoute(filters.value, next, null) }
function toggleRun(id: number) { selected.value = selected.value === id ? null : id; syncRoute(filters.value, page.value, selected.value) }
function setComparison(slot: 'a' | 'b', id: number) {
  if (slot === 'a') {
    compareA.value = compareA.value === id ? null : id
    if (compareA.value === compareB.value) compareB.value = null
  } else {
    compareB.value = compareB.value === id ? null : id
    if (compareB.value === compareA.value) compareA.value = null
  }
  syncRoute(filters.value, page.value, selected.value)
}
function clearComparison() {
  compareA.value = null
  compareB.value = null
  syncRoute(filters.value, page.value, selected.value)
}
</script>

<template>
  <div class="report-center research-ui">
    <PageHeading kicker="REPORT ARCHIVE / 05" title="报告中心" description="查看已发布运行的报告、质量说明和来源，导出属于同一固定运行的成果。">
      <template #actions><RouterLink class="research-link" to="/analysis">前往研究分析 ↗</RouterLink></template>
    </PageHeading>
    <UiCard><ReportSearch :active-snapshot="catalog.head?.snapshot_id" :initial-filters="filters" @apply="apply" /></UiCard>
    <UiCard aria-labelledby="published-heading">
      <header class="report-list-heading"><h2 id="published-heading">已发布研究运行</h2><span v-if="data" class="research-muted">{{ data.count }} 项 · 本页 {{ reports.length }} 项</span></header>
      <p v-if="loading" role="status">正在读取报告目录…</p>
      <p v-else-if="problem" class="research-warning" role="alert">{{ problem }} <UiButton @click="reload">重试</UiButton></p>
      <p v-else-if="!reports.length" class="research-muted">没有符合条件的已发布运行。可以清除筛选，或先运行分析并等待成果发布。</p>
      <ul v-else class="report-list">
        <ReportRun v-for="run in reports" :key="run.run_id" :run="run" :open="selected === run.run_id"
          :compare-a="compareA === run.run_id" :compare-b="compareB === run.run_id"
          @toggle="toggleRun" @compare-a="setComparison('a', $event)" @compare-b="setComparison('b', $event)" />
      </ul>
      <div v-if="page > 1 || data?.next" class="research-actions" role="group" aria-label="报告分页">
        <UiButton :disabled="loading || page === 1" @click="changePage(page - 1)">上一页</UiButton><span>第 {{ page }} 页</span>
        <UiButton :disabled="loading || !data?.next" @click="changePage(page + 1)">下一页</UiButton>
      </div>
    </UiCard>
    <section v-if="compareA !== null || compareB !== null" class="comparison-selection" aria-label="已选对照运行">
      <span>A：{{ compareA === null ? '未选择' : `运行 #${compareA}` }} · B：{{ compareB === null ? '未选择' : `运行 #${compareB}` }}</span>
      <UiButton @click="clearComparison">清除对照</UiButton>
    </section>
    <RunComparison v-if="compareA !== null && compareB !== null && compareA !== compareB"
      :left-id="compareA" :right-id="compareB" />
    <p v-else-if="compareA !== null || compareB !== null" class="research-muted">请再选择另一个不同的已发布运行，建立 A/B 对照。</p>
  </div>
</template>

<style scoped>
.report-center { display: grid; gap: .9rem; }
.report-list-heading { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; }
.report-list-heading h2 { color: var(--text-heading); font-size: 1.1rem; }
.report-list { margin: .65rem 0 0; padding: 0; list-style: none; }
.comparison-selection { display: flex; align-items: center; justify-content: space-between; gap: .75rem; flex-wrap: wrap; padding: .55rem .7rem; border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text-body); font-size: .84rem; }
.research-link { font-size: .88rem; }
</style>
