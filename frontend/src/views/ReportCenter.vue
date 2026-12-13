<script setup lang="ts">
import { computed, ref } from 'vue'
import { useCatalogHeadStore } from '../stores/catalogHead'
import { analysisApi } from '../api/analysis'
import { useAnalysisQuery } from '../components/analysis/useAnalysisQuery'
import ReportRun from '../components/reports/ReportRun.vue'
import ReportSearch, { type ReportFilters } from '../components/reports/ReportSearch.vue'
import PageHeading from '../components/ui/PageHeading.vue'
import UiButton from '../components/ui/UiButton.vue'
import UiCard from '../components/ui/UiCard.vue'
import '../components/analysis/research.css'

const catalog = useCatalogHeadStore()
const filters = ref<ReportFilters>({})
const page = ref(1)
const selected = ref<number | null>(null)
const { data, loading, problem, reload } = useAnalysisQuery((signal) => analysisApi.list({
  ...filters.value, status: 'succeeded', page: page.value,
}, signal))
const reports = computed(() => data.value?.results.filter((run) => run.status === 'succeeded') ?? [])
function apply(next: ReportFilters) { filters.value = next; changePage(1) }
function changePage(next: number) { selected.value = null; page.value = next }
</script>

<template>
  <div class="report-center research-ui">
    <PageHeading kicker="REPORT ARCHIVE / 05" title="报告中心" description="查看已发布运行的报告、质量说明和来源，导出属于同一固定运行的成果。">
      <template #actions><RouterLink class="research-link" to="/analysis">前往分析实验室 ↗</RouterLink></template>
    </PageHeading>
    <UiCard><ReportSearch :active-snapshot="catalog.head?.snapshot_id" @apply="apply" /></UiCard>
    <UiCard aria-labelledby="published-heading">
      <header class="report-list-heading"><h2 id="published-heading">已发布研究运行</h2><span v-if="data" class="research-muted">{{ data.count }} 项 · 本页 {{ reports.length }} 项</span></header>
      <p v-if="loading" role="status">正在读取报告目录…</p>
      <p v-else-if="problem" class="research-warning" role="alert">{{ problem }} <UiButton @click="reload">重试</UiButton></p>
      <p v-else-if="!reports.length" class="research-muted">没有符合条件的已发布运行。可以清除筛选，或先运行分析并等待成果发布。</p>
      <ul v-else class="report-list">
        <ReportRun v-for="run in reports" :key="run.run_id" :run="run" :open="selected === run.run_id" @toggle="selected = selected === $event ? null : $event" />
      </ul>
      <div v-if="page > 1 || data?.next" class="research-actions" role="group" aria-label="报告分页">
        <UiButton :disabled="loading || page === 1" @click="changePage(page - 1)">上一页</UiButton><span>第 {{ page }} 页</span>
        <UiButton :disabled="loading || !data?.next" @click="changePage(page + 1)">下一页</UiButton>
      </div>
    </UiCard>
  </div>
</template>

<style scoped>
.report-center { display: grid; gap: .9rem; }
.report-list-heading { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; }
.report-list-heading h2 { color: var(--text-heading); font-size: 1.1rem; }
.report-list { margin: .65rem 0 0; padding: 0; list-style: none; }
.research-link { font-size: .88rem; }
</style>
