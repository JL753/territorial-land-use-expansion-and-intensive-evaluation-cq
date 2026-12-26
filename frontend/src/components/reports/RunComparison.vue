<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { analysisApi, type ResultRow, type Run } from '../../api/analysis'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import { compareRuns, sharedMetrics } from './runComparison'

const props = defineProps<{ leftId: number; rightId: number }>()

const { data: pair, loading: loadingRuns, problem: runProblem, reload: reloadRuns } = useAnalysisQuery(async (signal) => {
  const [left, right] = await Promise.all([
    analysisApi.run(props.leftId, signal),
    analysisApi.run(props.rightId, signal),
  ])
  return { left, right }
})
const compatibility = computed(() => pair.value ? compareRuns(pair.value.left, pair.value.right) : null)
const metricOptions = computed(() => pair.value ? sharedMetrics(pair.value.left, pair.value.right) : [])
const metricKey = ref('')
const selectedMetric = computed(() => metricOptions.value.find((item) => item.key === metricKey.value) ?? metricOptions.value[0] ?? null)
const yearOptions = computed(() => selectedMetric.value?.years ?? [])
const year = ref<number | null>(null)

watch(metricOptions, (options) => {
  if (!options.some((item) => item.key === metricKey.value)) metricKey.value = options[0]?.key ?? ''
}, { immediate: true })
watch(yearOptions, (years) => {
  if (!years.includes(year.value ?? 0)) year.value = years[years.length - 1] ?? null
}, { immediate: true })

async function readAllRows(runId: number, metric: string, selectedYear: number, signal: AbortSignal): Promise<ResultRow[]> {
  const rows: ResultRow[] = []
  for (let page = 1; page <= 100; page++) {
    const result = await analysisApi.rows(runId, { metric, year: selectedYear, page }, signal)
    rows.push(...result.results)
    if (!result.next) return rows
  }
  throw new Error('结果页数超过安全读取上限，请缩小区县范围后重试。')
}

const { data: comparedRows, loading: loadingRows, problem: rowsProblem, reload: reloadRows } = useAnalysisQuery(async (signal) => {
  const current = pair.value
  const metric = selectedMetric.value
  const selectedYear = year.value
  if (!current || !compatibility.value?.comparable || !metric || selectedYear === null) return null
  const [leftRows, rightRows] = await Promise.all([
    readAllRows(current.left.run_id, metric.key, selectedYear, signal),
    readAllRows(current.right.run_id, metric.key, selectedYear, signal),
  ])
  const leftByRegion = new Map(leftRows.map((row) => [row.region_code, row]))
  const rightByRegion = new Map(rightRows.map((row) => [row.region_code, row]))
  const codes = new Set([...current.left.region_codes, ...current.right.region_codes, ...leftByRegion.keys(), ...rightByRegion.keys()])
  return [...codes].map((regionCode) => {
    const left = leftByRegion.get(regionCode)
    const right = rightByRegion.get(regionCode)
    const leftValue = left?.value ?? null
    const rightValue = right?.value ?? null
    return {
      regionCode,
      leftValue,
      rightValue,
      delta: leftValue !== null && rightValue !== null ? rightValue - leftValue : null,
      unit: left?.unit ?? right?.unit ?? metric.unit,
    }
  }).sort((a, b) => {
    if (a.delta === null && b.delta === null) return 0
    if (a.delta === null) return 1
    if (b.delta === null) return -1
    return Math.abs(b.delta) - Math.abs(a.delta)
  })
})

const matchedCount = computed(() => comparedRows.value?.filter((row) => row.leftValue !== null && row.rightValue !== null).length ?? 0)
const number = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 8 })
function format(value: number | null) { return value === null ? '缺测' : number.format(value) }
function basisLabel(run: Run) {
  const p = run.parameters
  if (run.kind === 'expansion') return ['产品', p.product ?? '未标注', '目标类别', p.built_class ?? '未标注'].join(' ')
  if (run.kind === 'intensive') return ['面积运行', `#${p.area_run_id ?? '未标注'}`, '权重', p.weight_mode ?? '未标注'].join(' ')
  return ['扩张运行', `#${p.expansion_run_id ?? '未标注'}`, '集约运行', `#${p.intensive_run_id ?? '未标注'}`].join(' ')
}
</script>

<template>
  <section class="run-comparison research-panel" aria-label="运行对比">
    <header class="comparison-heading">
      <div><p class="research-kicker">RUN COMPARISON / F23</p><h2>固定运行对照</h2></div>
      <p v-if="pair" class="research-ident">A #{{ pair.left.run_id }}　↔　B #{{ pair.right.run_id }}</p>
    </header>
    <p v-if="loadingRuns" role="status">正在读取两次固定运行…</p>
    <p v-else-if="runProblem" class="research-warning" role="alert">{{ runProblem }} <button type="button" @click="reloadRuns">重试</button></p>
    <template v-else-if="pair && compatibility">
      <div class="comparison-meta">
        <div><strong>A · {{ pair.left.title }}</strong><span>快照 #{{ pair.left.snapshot_id }} · 边界 #{{ pair.left.boundary_edition_id }} · {{ pair.left.method_version }}</span><span>{{ basisLabel(pair.left) }}</span></div>
        <div><strong>B · {{ pair.right.title }}</strong><span>快照 #{{ pair.right.snapshot_id }} · 边界 #{{ pair.right.boundary_edition_id }} · {{ pair.right.method_version }}</span><span>{{ basisLabel(pair.right) }}</span></div>
      </div>
      <p :class="compatibility.comparable ? 'comparison-ok' : 'research-warning'">{{ compatibility.reason }}</p>
      <p v-if="compatibility.note" class="research-muted">{{ compatibility.note }}</p>
      <p v-if="compatibility.comparable" class="research-muted">差值仅表示 B 相对 A 的数值变化，不直接代表优劣；排名等反向指标需结合指标方向解释。</p>
      <template v-if="compatibility.comparable">
        <div v-if="metricOptions.length" class="comparison-controls">
          <label>共同指标
            <select v-model="metricKey" name="comparison-metric">
              <option v-for="item in metricOptions" :key="item.key" :value="item.key">{{ item.label }}（{{ item.unit }}）</option>
            </select>
          </label>
          <label>共同年份
            <select v-model.number="year" name="comparison-year">
              <option v-for="item in yearOptions" :key="item" :value="item">{{ item }}</option>
            </select>
          </label>
          <span v-if="comparedRows" class="research-ident">共同有效区县 {{ matchedCount }} / {{ comparedRows.length }}</span>
        </div>
        <p v-if="!metricOptions.length" class="research-muted">两次运行没有相同单位、相同年份的指标，暂不能进行数值对照。</p>
        <p v-else-if="loadingRows" role="status">正在按区划代码对齐区县结果…</p>
        <p v-else-if="rowsProblem" class="research-warning" role="alert">{{ rowsProblem }} <button type="button" @click="reloadRows">重试</button></p>
        <div v-else-if="comparedRows" class="comparison-table-wrap">
          <table>
            <thead><tr><th scope="col">区县代码</th><th scope="col">A · {{ selectedMetric?.label }}</th><th scope="col">B · {{ selectedMetric?.label }}</th><th scope="col">差值（B−A）</th></tr></thead>
            <tbody>
              <tr v-for="row in comparedRows" :key="row.regionCode">
                <th scope="row">{{ row.regionCode }}</th>
                <td>{{ format(row.leftValue) }} <small v-if="row.leftValue !== null">{{ row.unit }}</small></td>
                <td>{{ format(row.rightValue) }} <small v-if="row.rightValue !== null">{{ row.unit }}</small></td>
                <td>
                  {{ format(row.delta) }} <small v-if="row.delta !== null">{{ row.unit }}</small>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </template>
  </section>
</template>

<style scoped>
.run-comparison { display: grid; gap: .75rem; min-width: 0; }
.comparison-heading, .comparison-meta, .comparison-controls { display: flex; align-items: center; justify-content: space-between; gap: .75rem; flex-wrap: wrap; }
.comparison-heading h2 { margin: .2rem 0 0; color: var(--text-heading); font-size: 1.08rem; }
.comparison-meta { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.comparison-meta > div { display: grid; gap: .3rem; min-width: 0; padding: .65rem; border: 1px solid var(--line); border-radius: var(--radius-sm); }
.comparison-meta span, .comparison-meta strong { overflow-wrap: anywhere; }
.comparison-meta span { color: var(--text-muted); font-size: .76rem; }
.comparison-ok { margin: 0; color: var(--positive); font-weight: 650; }
.comparison-controls { justify-content: flex-start; }
.comparison-controls label { display: grid; gap: .3rem; color: var(--text-muted); font-size: .8rem; }
.comparison-table-wrap { overflow-x: auto; border: 1px solid var(--line); border-radius: var(--radius-sm); }
table { width: 100%; min-width: 38rem; border-collapse: collapse; font-size: .84rem; font-variant-numeric: tabular-nums; }
th, td { padding: .55rem .7rem; border-bottom: 1px solid var(--line); text-align: right; white-space: nowrap; }
th:first-child, td:first-child { text-align: left; }
thead { background: var(--surface-inset); }
tbody tr:last-child th, tbody tr:last-child td { border-bottom: 0; }
small { color: var(--text-muted); }
@media (max-width: 48rem) { .comparison-meta { grid-template-columns: 1fr; } }
</style>
