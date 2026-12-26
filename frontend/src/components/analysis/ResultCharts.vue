<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { analysisApi, type Run } from '../../api/analysis'
import { ApiError } from '../../api/http'
import { metricYears, selectionQuery, type ResultSelection, type SelectionFocus } from '../../stores/selection'
import { useThemeStore } from '../../stores/theme'
import { associationOption, chartPalette, countyLabel, groupOption, rankingOption, sensitivityOption, transitionOption, trendOption, trendRows } from './chartOptions'
import { rankedRows, sensitivityExtent, transitionTotals } from './chartData'
import { periodLabel, resultNumber } from './resultText'
import { useAnalysisQuery } from './useAnalysisQuery'
import ChartPanel from './ChartPanel.vue'
import type { ChartOption } from './echartsSetup'

const props = defineProps<{ run: Run; focus: ResultSelection; names?: Record<string, string>; chooseMetric?: boolean }>()
const emit = defineEmits<{ pick: [focus: Partial<SelectionFocus>] }>()
type ChartKind = 'trend' | 'ranking' | 'transitions' | 'patterns' | 'sensitivity' | 'association' | 'groups' | 'correlation' | 'spatial'
const labels: Record<ChartKind, string> = { trend: '趋势', ranking: '排行', transitions: '地类转移', patterns: '扩张空间特征',
  sensitivity: '权重敏感性', association: '扩张-集约关联', groups: '分组均值', correlation: '指标相关性', spatial: '空间自相关' }
const county = computed(() => props.focus.regionCode)
const { data: charts, loading, problem, reload } = useAnalysisQuery(async (signal) => {
  const { run_id, snapshot_id } = props.run
  const result = await analysisApi.charts(run_id, county.value ?? undefined, signal)
  if (result.run_id !== run_id || result.snapshot_id !== snapshot_id) {
    throw new ApiError(0, 'chart_scope_mismatch', '图表与固定运行或资料快照不匹配。')
  }
  return result
})
const kind = ref<ChartKind>('trend')
const hasRanking = computed(() => props.run.metrics.some((item) => item.key === 'topsis_rank'))
const kinds = computed<ChartKind[]>(() => props.run.kind === 'association'
  ? props.run.method_version === 'matched-spatial-v2' ? ['association', 'spatial'] : ['association']
  : props.run.kind === 'intensive' ? (hasRanking.value ? ['ranking', 'sensitivity', 'trend', 'correlation'] : ['sensitivity', 'trend', 'correlation']) : ['trend', 'transitions', 'patterns'])
watch(() => props.run.run_id, () => {
  kind.value = props.run.kind === 'association' ? 'association' : props.run.kind === 'intensive' && hasRanking.value ? 'ranking' : 'trend'
}, { immediate: true })
const metric = computed(() => props.run.metrics.find((item) => item.key === props.focus.metric) ?? props.run.metrics[0])
const years = computed(() => metricYears(props.run, metric.value))
const figureMetrics = computed(() => {
  if (!charts.value) return []
  const keys = new Set(charts.value.series.map((row) => row.metric))
  return props.run.metrics.filter((item) => keys.has(item.key) || item.key === metric.value?.key)
})
const mapMetric = computed(() => props.run.metrics.some((item) => item.key === 'topsis_score') ? 'topsis_score' : 'topsis_rank')
const theme = useThemeStore()
const palette = computed(() => chartPalette(theme.active.dark))
const option = computed<ChartOption | null>(() => {
  const value = charts.value, m = metric.value, colors = palette.value
  if (!value) return null
  if (kind.value === 'trend') return m ? trendOption(props.run, m, value.series, county.value, props.names, colors) : null
  if (kind.value === 'ranking') return value.ranking.length ? rankingOption(props.run, value.ranking, props.focus.year, props.names, 15, colors) : null
  if (kind.value === 'transitions') return value.transitions.length ? transitionOption(props.run, value.transitions, colors) : null
  if (kind.value === 'sensitivity') return value.sensitivity && value.sensitivity.rank_ranges.length ? sensitivityOption(props.run, value.sensitivity, props.names, colors) : null
  if (kind.value === 'association') return value.scatter.length ? associationOption(props.run, value.scatter, value.association, props.names, colors) : null
  return null
})
const groupsOption = computed<ChartOption | null>(() => charts.value && charts.value.groups.length ? groupOption(props.run, charts.value.groups, palette.value) : null)
const trendTwin = computed(() => metric.value ? trendRows(props.run, metric.value.key, charts.value?.series ?? [], county.value).points : [])
const alt = computed(() => {
  const value = charts.value
  if (!value) return '结果图形尚未读取。'
  const name = county.value ? `所选区县 ${countyLabel(county.value, props.names)}` : `运行 #${props.run.run_id} 的全部区县`
  if (kind.value === 'trend') return `${county.value ? name : '按区划代码排序的前四县'}，${metric.value?.label ?? '指标'}趋势折线，单位 ${metric.value?.unit ?? ''}；缺测不连线。`
  if (kind.value === 'ranking') return `${name}，${props.focus.year ?? ''}年集约利用名次，绘制前 ${rankedRows(value.ranking, props.focus.year).slice(0, 15).length} 县。`
  if (kind.value === 'transitions') return `${name}，地类转移面积最大的 ${transitionTotals(value.transitions).slice(0, 12).length} 对，单位 km²。`
  if (kind.value === 'sensitivity') return `${name}，权重敏感性名次跨度 ${sensitivityExtent(value.sensitivity?.rank_ranges ?? null)} 名以内。`
  if (kind.value === 'correlation') return `按年度县级横截面计算指标 Spearman 相关系数；绝对值达到 ${value.correlation_threshold ?? 0.8} 时提示潜在冗余，不自动剔除指标。`
  if (kind.value === 'spatial') return '基于固定区县边界构建 Queen 邻接行标准化权重，分别计算扩张强度和集约得分的 Global Moran’s I 与局部 LISA；置换检验不作因果解释。'
  if (kind.value === 'patterns') return '逐县展示建设用地空间重心位移、方位角及新增像元与期初建成类的四邻域邻接结构；未知邻接单独统计，不将像元邻接直接解释为斑块形态分类。'
  return `${name}，扩张强度与集约得分散点，n=${value.association?.n ?? value.scatter.length}；附中位数四象限分组，描述性口径，不证明因果。`
})
function pickChart(data: Record<string, unknown>) {
  const code = data.region_code, year = data.year, dataMetric = data.metric
  if (typeof code !== 'string') return
  emit('pick', { regionCode: code, ...(typeof year === 'number' ? { year } : {}),
    ...(typeof dataMetric === 'string' ? { metric: dataMetric } : {}) })
}
const rankTwin = computed(() => rankedRows(charts.value?.ranking ?? [], props.focus.year).slice(0, 15))
const rangeTwin = computed(() => [...(charts.value?.sensitivity?.rank_ranges ?? [])].sort((a, b) => a.max_rank - b.max_rank).slice(0, 40))
const transitionTwin = computed(() => transitionTotals(charts.value?.transitions ?? []).slice(0, 40))
const scatterTwin = computed(() => (charts.value?.scatter ?? []).slice(0, 40))
const correlationTwin = computed(() => [...(charts.value?.indicator_correlations ?? [])]
  .sort((a, b) => a.year - b.year || Number(b.high_correlation) - Number(a.high_correlation)
    || a.indicator_a.localeCompare(b.indicator_a) || a.indicator_b.localeCompare(b.indicator_b)))
const correlationThreshold = computed(() => charts.value?.correlation_threshold ?? 0.8)
const quadrantRows = computed(() => charts.value?.quadrants ?? [])
const quadrantThresholds = computed(() => charts.value?.quadrant_thresholds ?? null)
const quadrantNames = { HH: '高扩张-高集约', HL: '高扩张-低集约', LH: '低扩张-高集约', LL: '低扩张-低集约' } as const
const quadrantCounts = computed(() => {
  const counts = { HH: 0, HL: 0, LH: 0, LL: 0 }
  for (const row of quadrantRows.value) counts[row.quadrant]++
  return counts
})
const spatialDiagnostics = computed(() => {
  const value = charts.value?.spatial_autocorrelation
  if (!value) return []
  return [
    { key: 'expansion_intensity_pct', label: '年均扩张强度', metricKey: 'local_moran_i_expansion', value: value.expansion_intensity_pct },
    { key: 'intensive_score', label: '集约利用得分', metricKey: 'local_moran_i_intensive', value: value.intensive_score },
  ] as const
})
const spatialRows = computed(() => spatialDiagnostics.value.flatMap((item) =>
  item.value.local.map((row) => ({ ...row, variable_label: item.label, metric_key: item.metricKey })),
))
const spatialIslands = computed(() => spatialDiagnostics.value.filter((item) => item.value.islands.length > 0))
const patternRows = computed(() => (charts.value?.adjacency ?? []).map((row) => {
  const total = row.known_gain_pixels !== null && row.unknown_adjacency_pixels !== null
    ? row.known_gain_pixels + row.unknown_adjacency_pixels : null
  return {
    ...row,
    total_pixels: total,
    adjacent_share_total: total && row.adjacent_pixels !== null ? row.adjacent_pixels / total : null,
    non_adjacent_share_total: total && row.non_adjacent_pixels !== null ? row.non_adjacent_pixels / total : null,
  }
}))
const hasPatternBars = computed(() => patternRows.value.some((row) => row.total_pixels !== null))
function shareLabel(value: number | null) {
  return value === null ? '—' : `${(value * 100).toFixed(1)}%`
}
function barWidth(value: number | null) {
  return value === null ? '0%' : `${(value * 100).toFixed(1)}%`
}
</script>

<template>
  <section class="result-charts" aria-label="固定运行的图表">
    <div class="research-actions chart-toolbar">
      <button v-for="item in kinds" :key="item" type="button" :data-chart-kind="item" :aria-pressed="kind === item"
        class="chart-kind" :class="{ active: kind === item }" @click="kind = item">{{ labels[item] }}</button>
      <slot name="filters" />
      <label v-if="chooseMetric && kind === 'trend' && figureMetrics.length">趋势指标
        <select name="figure-metric" :value="focus.metric ?? ''" @change="$emit('pick', { metric: ($event.target as HTMLSelectElement).value })">
          <option v-for="item in figureMetrics" :key="item.key" :value="item.key">{{ item.label }}（{{ item.unit }}）</option>
        </select>
      </label>
      <label v-if="years.length">年份 <select name="figure-year" :value="focus.year ?? ''" @change="$emit('pick', { year: Number(($event.target as HTMLSelectElement).value) })">
        <option v-for="year in years" :key="year" :value="year">{{ year }}</option>
      </select></label>
      <RouterLink v-if="focus.year !== null && focus.metric !== null" class="open-map" data-action="open-result-map"
        :to="{ path: '/map', query: selectionQuery(focus) }">在专题地图打开当前选择</RouterLink>
    </div>
    <p v-if="loading" role="status">正在读取固定运行的图表数据…</p>
    <p v-else-if="problem" class="research-warning" role="alert">{{ problem }} <button type="button" @click="reload">重试</button></p>
    <template v-else-if="charts">
      <p v-if="kind === 'trend' && !county" class="research-muted">按区划代码展示运行范围内前四县；选择区县可查看单县趋势。</p>
      <p v-if="kind === 'transitions'" class="research-muted">绘制面积最大的 12 对，表格列出前 40 对。</p>
      <ChartPanel v-if="kind !== 'correlation' && kind !== 'spatial' && kind !== 'patterns'" :key="`${kind}:${kind === 'trend' ? metric?.key ?? '' : ''}`" :kind="kind" :title="labels[kind]" :alt="alt" :options="option" :run="run" :year="focus.year" @pick="pickChart">
        <table v-if="kind === 'trend'" class="twin" aria-label="趋势表格视图">
          <thead><tr><th scope="col">区县</th><th scope="col">期次</th><th scope="col">数值</th></tr></thead>
          <tbody><tr v-for="row in trendTwin" :key="`${row.region_code}:${row.year}`">
            <td>{{ countyLabel(row.region_code, names) }}</td><td>{{ periodLabel(row.year, row.start_year) }}</td>
            <td>{{ resultNumber(row.value) }} {{ row.unit }}</td>
          </tr></tbody>
        </table>
        <table v-else-if="kind === 'ranking'" class="twin" aria-label="名次表格视图">
          <thead><tr><th scope="col">区县</th><th scope="col">名次</th><th scope="col">年份</th></tr></thead>
          <tbody><tr v-for="row in rankTwin" :key="`${row.region_code}:${row.year}`">
            <td><button type="button" :data-chart-region="row.region_code" :data-year="row.year" :data-metric="mapMetric" @click="$emit('pick', { regionCode: row.region_code, year: row.year, metric: mapMetric })">{{ countyLabel(row.region_code, names) }}</button></td>
            <td>{{ resultNumber(row.value) }}</td><td>{{ row.year }}</td>
          </tr></tbody>
        </table>
        <table v-else-if="kind === 'sensitivity'" class="twin" aria-label="敏感性表格视图">
          <thead><tr><th scope="col">区县</th><th scope="col">年份</th><th scope="col">名次跨度</th></tr></thead>
          <tbody><tr v-for="row in rangeTwin" :key="`${row.region_code}:${row.year}`">
            <td><button type="button" :data-chart-region="row.region_code" :data-year="row.year" :data-metric="mapMetric" @click="$emit('pick', { regionCode: row.region_code, year: row.year, metric: mapMetric })">{{ countyLabel(row.region_code, names) }}</button></td>
            <td>{{ row.year }}</td><td>{{ row.min_rank }}–{{ row.max_rank }}（{{ row.max_rank - row.min_rank + 1 }}）</td>
          </tr></tbody>
        </table>
        <table v-else-if="kind === 'transitions'" class="twin" aria-label="转移矩阵表格视图">
          <thead><tr><th scope="col">转移对</th><th scope="col">面积 km²</th></tr></thead>
          <tbody><tr v-for="row in transitionTwin" :key="`${row.from_label}:${row.to_label}`">
            <td>{{ row.from_label }} → {{ row.to_label }}</td><td>{{ resultNumber(row.area_km2) }}</td>
          </tr></tbody>
        </table>
        <table v-else-if="kind === 'association'" class="twin" aria-label="散点表格视图">
          <thead><tr><th scope="col">区县</th><th scope="col">期次</th><th scope="col">强度</th><th scope="col">得分</th></tr></thead>
          <tbody><tr v-for="row in scatterTwin" :key="`${row.region_code}:${row.year}`">
            <td><button type="button" :data-chart-region="row.region_code" :data-year="row.year" data-metric="association_topsis_score" @click="$emit('pick', { regionCode: row.region_code, year: row.year, metric: 'association_topsis_score' })">{{ countyLabel(row.region_code, names) }}</button></td>
            <td>{{ periodLabel(row.year, row.start_year) }}</td>
            <td>{{ resultNumber(row.x) }} {{ row.x_unit }}</td><td>{{ resultNumber(row.y) }} {{ row.y_unit }}</td>
          </tr></tbody>
        </table>
      </ChartPanel>
      <section v-else-if="kind === 'correlation'" class="correlation-panel" aria-label="年度指标相关性诊断">
        <p>按每个年度的县级横截面计算 Spearman ρ，避免把共同时间趋势误当成指标冗余。|ρ| ≥ {{ correlationThreshold.toFixed(1) }} 标记为高相关；该结果只作诊断，不自动删除指标。</p>
        <p v-if="!correlationTwin.length" class="research-muted">本次运行少于两项非恒定指标，暂无可计算的指标组合。</p>
        <table v-else class="twin" aria-label="指标相关性诊断表">
          <thead><tr><th scope="col">年份</th><th scope="col">指标 A</th><th scope="col">指标 B</th><th scope="col">Spearman ρ</th><th scope="col">样本数</th><th scope="col">诊断</th></tr></thead>
          <tbody><tr v-for="row in correlationTwin" :key="row.year + ':' + row.indicator_a + ':' + row.indicator_b" :data-high-correlation="row.high_correlation">
            <td>{{ row.year }}</td><td>{{ row.indicator_a_label }}</td><td>{{ row.indicator_b_label }}</td>
            <td>{{ row.rho === null ? '—' : row.rho.toFixed(3) }}</td><td>{{ row.n }}</td>
            <td>{{ row.reason ? '无法计算：' + row.reason : row.high_correlation ? '高相关，检查指标冗余' : '未触发阈值' }}</td>
          </tr></tbody>
        </table>
      </section>
      <section v-else-if="kind === 'spatial'" class="spatial-panel" aria-label="全局与局部空间自相关诊断">
        <p>权重：Queen 邻接、行标准化。Global Moran's I 使用 {{ charts.spatial_autocorrelation?.permutations ?? 999 }} 次随机置换；局部 LISA 使用条件置换与 Benjamini-Hochberg FDR 校正（α={{ charts.spatial_autocorrelation?.alpha ?? 0.05 }}）。仅描述空间集聚，不代表因果关系。</p>
        <p v-if="!charts.spatial_autocorrelation" class="research-muted">该历史运行没有保存空间自相关产物；请使用当前关联分析方法重新运行。</p>
        <p v-else-if="!charts.spatial_autocorrelation.available" class="research-warning">空间诊断不可用：固定区县边界几何无效或缺失。请先核验边界拓扑，不会自动改用其他权重矩阵。</p>
        <template v-else>
          <div class="spatial-summary">
            <article v-for="item in spatialDiagnostics" :key="item.key">
              <span>{{ item.label }}</span>
              <strong>{{ resultNumber(item.value.global_moran.i) }}</strong>
              <small>Global Moran's I · n={{ item.value.global_moran.n }}</small>
              <small>置换 p={{ resultNumber(item.value.global_moran.p_value) }}</small>
              <small v-if="item.value.global_moran.reason">无法计算：{{ item.value.global_moran.reason }}</small>
            </article>
          </div>
          <p class="research-muted">固定边界 {{ charts.spatial_autocorrelation.geometry_count }} 个；随机种子 {{ charts.spatial_autocorrelation.seed }}。孤岛区县不参与 Moran/LISA 计算，单独列出。</p>
          <div v-if="spatialRows.length" class="spatial-table-wrap" tabindex="0" role="region" aria-label="局部 LISA 数值表">
            <table class="twin spatial-table" aria-label="局部 LISA 区县结果">
              <thead><tr><th scope="col">区县</th><th scope="col">变量</th><th scope="col">Local I</th><th scope="col">p 值</th><th scope="col">FDR q 值</th><th scope="col">空间类型</th><th scope="col">邻居数</th></tr></thead>
              <tbody><tr v-for="row in spatialRows" :key="row.variable_label + ':' + row.region_code" :data-cluster="row.cluster">
                <td><button type="button" @click="$emit('pick', { regionCode: row.region_code, year: props.run.available_years[0], metric: row.metric_key })">{{ countyLabel(row.region_code, names) }}</button></td>
                <td>{{ row.variable_label }}</td><td>{{ row.local_i.toFixed(4) }}</td><td>{{ row.p_value.toFixed(3) }}</td><td>{{ row.q_value.toFixed(3) }}</td>
                <td>{{ row.cluster }}<small v-if="row.cluster === 'NS'">（未通过 FDR）</small></td><td>{{ row.neighbors }}</td>
              </tr></tbody>
            </table>
          </div>
          <p v-else class="research-muted">当前有效邻接样本不足或指标为常数，暂无局部 LISA 结果。</p>
          <p v-for="item in spatialIslands" :key="item.key + ':islands'" class="research-muted">
            {{ item.label }}孤岛区县：{{ item.value.islands.map((code) => countyLabel(code, names)).join('、') }}
          </p>
        </template>
      </section>
      <section v-else class="pattern-panel" aria-label="扩张重心与新增像元邻接结构">
        <p>本页同时展示建设用地空间重心位移，以及新增建成类像元与期初建成类的四邻域邻接关系。若存在已知建成类四邻居，优先归为邻接新增；未发现已知建成邻居且四邻域含 NoData 时归为邻接未知。邻接新增比例以可判读新增像元为分母。该指标不是基于完整斑块形态的填充式、边缘式或跳跃式分类。</p>
        <p v-if="!patternRows.length" class="research-muted">该运行没有可展示的邻接与重心诊断记录。</p>
        <div v-else class="pattern-table-wrap" tabindex="0" role="region" aria-label="扩张空间特征表格">
          <table class="twin pattern-table" aria-label="区县扩张空间特征明细">
            <thead><tr><th scope="col">区县</th><th scope="col">期间</th><th scope="col">重心位移 m</th><th scope="col">方位角 °</th><th scope="col">邻接新增像元</th><th scope="col">非邻接新增像元</th><th scope="col">邻接未知像元</th><th scope="col">已知新增邻接占比</th><th scope="col">未知邻接占比</th></tr></thead>
            <tbody><tr v-for="row in patternRows" :key="`${row.region_code}:${row.start_year}:${row.year}`">
              <td><button type="button" @click="$emit('pick', { regionCode: row.region_code, year: row.year, metric: 'displacement_m' })">{{ countyLabel(row.region_code, names) }}</button></td>
              <td>{{ periodLabel(row.year, row.start_year) }}</td>
              <td>{{ resultNumber(row.displacement_m) }}</td><td>{{ resultNumber(row.bearing_deg) }}</td>
              <td><button type="button" @click="$emit('pick', { regionCode: row.region_code, year: row.year, metric: 'adjacent_pixels' })">{{ resultNumber(row.adjacent_pixels) }}</button></td>
              <td>{{ resultNumber(row.non_adjacent_pixels) }}</td><td>{{ resultNumber(row.unknown_adjacency_pixels) }}</td>
              <td>{{ shareLabel(row.adjacent_share_known) }}</td><td>{{ shareLabel(row.unknown_share_total) }}</td>
            </tr></tbody>
          </table>
        </div>
        <div v-if="hasPatternBars" class="pattern-legend" aria-label="邻接结构图例">
          <span><i class="pattern-adjacent" />邻接新增</span><span><i class="pattern-nonadjacent" />非邻接新增</span><span><i class="pattern-unknown" />邻接未知</span>
        </div>
        <div v-for="row in patternRows" :key="`${row.region_code}:${row.start_year}:${row.year}:bar`" class="pattern-bar-row">
          <span>{{ countyLabel(row.region_code, names) }}</span>
          <div class="pattern-bar" role="img" :aria-label="`${countyLabel(row.region_code, names)} ${periodLabel(row.year, row.start_year)} 邻接新增 ${shareLabel(row.adjacent_share_total)}，非邻接新增 ${shareLabel(row.non_adjacent_share_total)}，未知 ${shareLabel(row.unknown_share_total)}`">
            <i class="pattern-adjacent" :style="{ width: barWidth(row.adjacent_share_total) }" />
            <i class="pattern-nonadjacent" :style="{ width: barWidth(row.non_adjacent_share_total) }" />
            <i class="pattern-unknown" :style="{ width: barWidth(row.unknown_share_total) }" />
          </div>
        </div>
      </section>
      <section v-if="kind === 'association'" class="quadrant-panel" aria-label="扩张与集约四象限分析">
        <p v-if="quadrantThresholds">按匹配区县样本中位数划分，扩张阈值 {{ quadrantThresholds.x.toFixed(3) }}，集约阈值 {{ quadrantThresholds.y.toFixed(3) }}；高值采用大于等于阈值。四象限是相对分组，不是政策等级。</p>
        <p v-else class="research-muted">有效配对区县不足，无法划分四象限。</p>
        <div v-if="quadrantThresholds" class="quadrant-grid">
          <article v-for="key in ['HH', 'HL', 'LH', 'LL'] as const" :key="key">
            <span>{{ quadrantNames[key] }}</span><strong>{{ quadrantCounts[key] }}</strong><small>区县</small>
          </article>
        </div>
        <table v-if="quadrantRows.length" class="twin" aria-label="区县四象限分组明细">
          <thead><tr><th scope="col">区县</th><th scope="col">扩张强度</th><th scope="col">集约得分</th><th scope="col">象限</th></tr></thead>
          <tbody><tr v-for="row in quadrantRows" :key="row.region_code">
            <td>{{ props.names?.[row.region_code] ?? row.region_code }}</td><td>{{ row.x.toFixed(3) }}</td><td>{{ row.y.toFixed(3) }}</td><td>{{ row.label }}</td>
          </tr></tbody>
        </table>
      </section>
      <ChartPanel v-if="kind === 'association' && (charts?.groups.length ?? 0) > 0" kind="groups" title="分组均值（年均扩张强度）"
        :alt="`分组等权均值柱图，单位 %/年，共 ${charts?.groups.length ?? 0} 组。`" :options="groupsOption" :run="run" :year="focus.year" @pick="pickChart" />
      <p class="research-muted">逐县逐年的完整数值、单位与证据见同一运行的结果表和来源证据。</p>
    </template>
  </section>
</template>

<style scoped>
.result-charts { min-width: 0; border-top: 1px solid var(--line); }
.chart-toolbar { padding: .3rem 0; }
.chart-kind { padding: .28rem .6rem; }
.chart-kind.active { background: var(--surface-selected); border-color: var(--brand-500); color: var(--text-brand); font-weight: 650; }
.open-map { margin-left: auto; }
.twin { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
.twin th, .twin td { border-bottom: 1px solid var(--line); padding: .3rem .5rem; text-align: left; }
.twin button { border: 0; background: none; color: var(--text-brand); padding: 0; min-height: auto; }
.twin button:hover { background: none; text-decoration: underline; }
.correlation-panel { display: grid; gap: .5rem; padding: .6rem 0; }
.correlation-panel p { margin: 0; color: var(--text-muted); font-size: .8rem; line-height: 1.5; }
.correlation-panel tr[data-high-correlation='true'] { background: var(--warning-surface); }
.spatial-panel { display: grid; gap: .6rem; padding: .65rem 0; }
.spatial-panel p { margin: 0; color: var(--text-muted); font-size: .8rem; line-height: 1.5; }
.spatial-summary { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .6rem; }
.spatial-summary article { display: grid; gap: .18rem; padding: .75rem; border: 1px solid var(--line); border-radius: var(--radius-md); background: var(--surface-field); }
.spatial-summary span, .spatial-summary small { color: var(--text-muted); font-size: .75rem; }
.spatial-summary strong { color: var(--text-heading); font: 700 1.45rem var(--font-mono); }
.spatial-table-wrap { max-width: 100%; overflow: auto; }
.spatial-table { min-width: 42rem; }
.spatial-table tr[data-cluster='HH'], .spatial-table tr[data-cluster='LL'] { background: var(--positive-surface); }
.spatial-table tr[data-cluster='HL'], .spatial-table tr[data-cluster='LH'] { background: var(--warning-surface); }
.spatial-table td small { display: block; color: var(--text-muted); font-size: .7rem; }
.pattern-panel { display: grid; gap: .6rem; padding: .65rem 0; }
.pattern-panel p { margin: 0; color: var(--text-muted); font-size: .8rem; line-height: 1.5; }
.pattern-table-wrap { max-width: 100%; overflow: auto; }
.pattern-table { min-width: 64rem; }
.pattern-bar-row { display: grid; grid-template-columns: minmax(5rem, 8rem) minmax(8rem, 1fr); align-items: center; gap: .6rem; color: var(--text-muted); font-size: .75rem; }
.pattern-bar { display: flex; overflow: hidden; height: .7rem; border-radius: 999px; background: var(--surface-field); }
.pattern-bar i { display: block; height: 100%; }
.pattern-adjacent { background: var(--positive); }
.pattern-nonadjacent { background: var(--brand-500); }
.pattern-unknown { background: var(--warning); }
.pattern-legend { display: flex; flex-wrap: wrap; gap: .8rem; color: var(--text-muted); font-size: .75rem; }
.pattern-legend span { display: inline-flex; align-items: center; gap: .3rem; }
.pattern-legend i { width: .65rem; height: .65rem; border-radius: .15rem; }
.quadrant-panel { display: grid; gap: .55rem; margin-top: .65rem; }
.quadrant-panel p { margin: 0; color: var(--text-muted); font-size: .8rem; line-height: 1.5; }
.quadrant-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .5rem; }
.quadrant-grid article { display: grid; gap: .15rem; padding: .65rem; border: 1px solid var(--line); border-radius: var(--radius-md); background: var(--surface-field); }
.quadrant-grid span { color: var(--text-muted); font-size: .72rem; }
.quadrant-grid strong { color: var(--text-heading); font-size: 1.25rem; }
.quadrant-grid small { color: var(--text-muted); }
@media (max-width: 48rem) {
  .quadrant-grid, .spatial-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
