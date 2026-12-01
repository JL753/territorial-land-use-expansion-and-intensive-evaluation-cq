<script setup lang="ts">
import { computed, ref } from 'vue'
import { analysisApi, type ResultRow } from '../../api/analysis'
import { useCatalogHeadStore } from '../../stores/catalogHead'
import { metricYears, selectionQuery } from '../../stores/selection'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import { useRunSelection } from '../analysis/useRunSelection'
import ResultRows from '../analysis/ResultRows.vue'
import SelectedCounty from '../analysis/SelectedCounty.vue'
import MapLegend from './MapLegend.vue'
import MapSurface from './MapSurface.vue'
import YearTimeline from './YearTimeline.vue'
import { hasWebGL2, type MapMode } from './atlas'
import { useAtlasLayers } from './useAtlasLayers'
import '../analysis/research.css'

const props = defineProps<{ overview?: boolean }>()
const catalog = useCatalogHeadStore()
const historyPage = ref(1)
const { data: history, loading: findingRuns, problem: historyProblem, reload } = useAnalysisQuery((signal) => analysisApi.list({ page: historyPage.value }, signal))
const recent = computed(() => history.value?.results.filter((entry) => entry.status === 'succeeded') ?? [])
const fallback = computed(() => recent.value[0]?.run_id ?? null)
const { selection, run, result, loading, problem, linkProblem, pick, openRun, refresh } = useRunSelection(fallback)
const metric = computed(() => result.value?.metrics.find((item) => item.key === selection.metric))
const years = computed(() => result.value ? metricYears(result.value, metric.value) : [])
const webgl = hasWebGL2()
const mode = ref<MapMode>(webgl ? '3d' : 'table')
const modeLabels: Record<MapMode, string> = { '3d': '3D 地球', '2d': '2D 地图', table: '结果表' }
const mapFailure = ref(''), reset = ref(0)
const requestedMap = computed(() => mode.value !== 'table' && !linkProblem.value && !problem.value)
const { province, city, area, provinces, cities, layer, names, loading: layerLoading, problem: layerProblem, reload: reloadLayer }
  = useAtlasLayers(result, () => selection.state, metric, requestedMap)
const resultQuery = computed(() => result.value ? selectionQuery(selection.state) : {})

function select(row: ResultRow) { pick({ regionCode: row.region_code, year: row.year, metric: row.metric }) }
function selectProvince(code: string) {
  province.value = code
  city.value = ''
  if (!code || !selection.regionCode?.startsWith(code.slice(0, 2))) pick({ regionCode: null })
}
function selectCity(code: string) {
  city.value = code
  if (code && !selection.regionCode?.startsWith(code.slice(0, 4))) pick({ regionCode: null })
}
function pickFeature(code: string) {
  const hit = layer.value.features.find((item) => item.properties.region_code === code)?.properties
  if (hit?.level === 'province') selectProvince(code)
  if (hit?.level === 'county') pick({ regionCode: code })
}
function chooseMode(next: MapMode) { mapFailure.value = ''; mode.value = next }
function rendererFailed() {
  mapFailure.value = `${modeLabels[mode.value]}未能渲染，已切换到同一运行的结果表。可重试或选择其他视图。`
  mode.value = 'table'
}
</script>

<template>
  <section class="geo-scene research-ui">
    <header class="scene-title">
      <p class="research-kicker">ATLAS / {{ overview ? '00' : '01' }}</p>
      <h2>{{ overview ? '指挥中心' : '三维专题地图' }}</h2>
      <p v-if="result" class="research-ident">运行 #{{ result.run_id }} · 快照 #{{ result.snapshot_id }} · {{ result.method_version }}</p>
    </header>
    <div class="scene-grid">
      <aside class="research-panel scene-side">
        <details open>
          <summary>资料与成果</summary>
          <p v-if="catalog.head">活动资料快照 #{{ catalog.head.snapshot_id }}</p>
          <p v-if="result" class="research-ident">固定边界 #{{ result.boundary_edition_id }} · 运行范围 {{ result.region_codes.length }} 县</p>
          <p v-if="result?.freshness" class="research-muted">{{ result.freshness.reason }}</p>
          <p v-if="historyProblem" class="research-warning" role="alert">{{ historyProblem }} <button type="button" @click="reload">重试</button></p>
          <label v-if="recent.length || result" class="run-picker">历史运行
            <select name="run_id" :value="result?.run_id ?? ''" @change="openRun(Number(($event.target as HTMLSelectElement).value))">
              <option value="" disabled>选择已发布运行</option>
              <option v-if="result && !recent.some((item) => item.run_id === result?.run_id)" :value="result.run_id">#{{ result.run_id }} · {{ result.title }}</option>
              <option v-for="entry in recent" :key="entry.run_id" :value="entry.run_id">#{{ entry.run_id }} · {{ entry.title }}</option>
            </select>
          </label>
          <div v-if="history?.next || historyPage > 1" class="research-actions">
            <button type="button" :disabled="historyPage === 1 || findingRuns" @click="historyPage--">上页运行</button>
            <button type="button" :disabled="!history?.next || findingRuns" @click="historyPage++">下页运行</button>
          </div>
          <RouterLink to="/data">前往数据接入中心</RouterLink>
          <RouterLink :to="{ path: '/analysis', query: resultQuery }">{{ result ? '查看任务与图表' : '进入数据分析室' }}</RouterLink>
          <RouterLink v-if="props.overview" :to="{ path: '/map', query: resultQuery }">打开专题地图</RouterLink>
        </details>
      </aside>
      <section class="research-panel viewport" aria-label="地图与结果">
        <div class="scene-toolbar">
          <div class="research-actions" role="group" aria-label="地图视图模式">
            <button v-for="(label, value) in modeLabels" :key="value" type="button" :data-map-mode="value" :aria-pressed="mode === value"
              :disabled="!webgl && value !== 'table'" @click="chooseMode(value)">{{ label }}</button>
          </div>
          <button v-if="requestedMap" type="button" @click="reset++">重置视角</button>
        </div>
        <p v-if="mapFailure" class="research-warning scene-message" role="alert">{{ mapFailure }}</p>
        <p v-else-if="!webgl" class="scene-message" role="status">当前环境无法使用 WebGL 2，正在使用同一运行的结果表。</p>
        <p v-if="linkProblem || problem" class="research-warning scene-message" role="alert">{{ linkProblem || problem }} <button v-if="problem" type="button" @click="refresh">重试</button></p>
        <p v-else-if="loading || findingRuns && !result" class="scene-message" role="status">正在读取运行…</p>
        <p v-else-if="run && !result" class="scene-message">该运行尚未发布结果。请在数据分析室查看进度。</p>
        <p v-else-if="!result" class="scene-message">当前没有已发布的运行。请先导入资料并执行专题任务。</p>
        <div v-if="result" class="research-controls scene-filters">
          <label>指标 <select name="metric" :value="selection.metric" @change="pick({ metric: ($event.target as HTMLSelectElement).value })">
            <option v-for="item in result.metrics" :key="item.key" :value="item.key">{{ item.label }}（{{ item.unit }}）</option>
          </select></label>
          <template v-if="requestedMap">
            <label>省级范围 <select name="province" :value="province" @change="selectProvince(($event.target as HTMLSelectElement).value)">
              <option value="">全国视角</option><option v-for="item in provinces" :key="item.code" :value="item.code">{{ item.name }}</option>
            </select></label>
            <label v-if="cities.length">市级范围 <select name="city" :value="city" @change="selectCity(($event.target as HTMLSelectElement).value)">
              <option value="">省内全部</option><option v-for="item in cities" :key="item.code" :value="item.code">{{ item.name }}</option>
            </select></label>
          </template>
        </div>
        <template v-if="requestedMap && mode !== 'table'">
          <MapSurface :key="mode" :mode="mode" :layer="layer" :area="area" :county="selection.regionCode" :reset="reset" @failed="rendererFailed" @pick="pickFeature" />
          <p v-if="layerLoading" class="scene-message" role="status">正在读取固定边界与县级结果…</p>
          <p v-else-if="layerProblem" class="research-warning scene-message" role="alert">{{ layerProblem }} <button type="button" data-action="retry-map-data" @click="reloadLayer">重试地图数据</button></p>
          <p v-else-if="result && !layer.features.length" class="research-muted scene-message">{{ area ? '所选范围没有可显示的几何。' : '没有可绘制的省级边界；可从省级范围加载区县。' }}</p>
          <p class="research-muted scene-message">边界来自固定资料快照，无在线底图。{{ mode === '3d' ? '柱高是当前地理范围内指标绝对量的有上限编码，不是楼高或地形高程；正负由色阶区分。' : '填色使用同运行、同指标色阶。' }}</p>
        </template>
        <template v-if="result && metric">
          <YearTimeline :years="years" :year="selection.year" @change="pick({ year: $event })" />
          <MapLegend :metric="metric" />
          <div v-if="mode === 'table'" class="result-access"><ResultRows :run="result" :year="selection.year" :metric="metric" :selected="selection.regionCode" @select="select" /></div>
          <details v-else class="result-access">
            <summary>查看同一运行的结果表</summary>
            <ResultRows :run="result" :year="selection.year" :metric="metric" :selected="selection.regionCode" :names="names" @select="select" />
          </details>
        </template>
      </section>
      <aside class="research-panel scene-side">
        <details open>
          <summary>区县档案</summary>
          <SelectedCounty v-if="result && selection.regionCode" :run="result" :county="selection.regionCode" :name="names[selection.regionCode]"
            :year="selection.year" :metric="metric" @pick="pick" />
          <p v-else class="research-muted">从地图边界或结果表选择区县，核对数值、期次和来源。</p>
        </details>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.geo-scene { min-height: calc(100svh - 9rem); background: #071321; padding: .9rem; }
.scene-title { width: fit-content; max-width: 100%; padding: .65rem 2rem .7rem 1rem; border-left: 3px solid #77d9e3; background: #163445; clip-path: polygon(0 0, 100% 0, 100% calc(100% - 1rem), calc(100% - 1rem) 100%, 0 100%); }
.scene-title p { margin-bottom: .25rem; }
.scene-grid { display: grid; grid-template-columns: minmax(11rem, 15rem) minmax(0, 1fr) minmax(11rem, 15rem); gap: .65rem; margin-top: .75rem; align-items: start; }
.scene-side details > a { display: block; margin-top: .7rem; }
.scene-toolbar, .scene-filters { padding: .35rem .65rem; }
.scene-toolbar { display: flex; gap: .5rem; justify-content: space-between; align-items: center; flex-wrap: wrap; background: #111f2c; }
.scene-toolbar button[aria-pressed="true"] { background: #1b4858; border-color: #70c5d1; font-weight: 650; }
.scene-message { margin: .55rem .65rem; overflow-wrap: anywhere; }
.research-ui .viewport { padding: 0; }
.result-access { padding: .65rem; border-top: 1px solid #315364; }
.run-picker { display: grid; gap: .4rem; margin: .6rem 0; }
.run-picker select { max-width: 100%; }
summary { cursor: pointer; font-weight: 650; }
@media (max-width: 70rem) { .scene-grid { grid-template-columns: minmax(11rem, 14rem) minmax(0, 1fr); } .scene-side:last-child { grid-column: 2; } }
@media (max-width: 48rem) { .geo-scene { padding: .45rem; } .scene-grid { grid-template-columns: minmax(0, 1fr); } .scene-side:last-child { grid-column: auto; } }
</style>
