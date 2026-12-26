<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { analysisApi, type ResultRow } from '../../api/analysis'
import { catalogPage, libraryApi, type TerrainGrid } from '../../api/library'
import { useCatalogHeadStore } from '../../stores/catalogHead'
import { metricYears, selectionQuery } from '../../stores/selection'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import { useRunSelection } from '../analysis/useRunSelection'
import ResultCharts from '../analysis/ResultCharts.vue'
import ResultRows from '../analysis/ResultRows.vue'
import PageHeading from '../ui/PageHeading.vue'
import SelectedCounty from '../analysis/SelectedCounty.vue'
import MapLayerDrawer from './MapLayerDrawer.vue'
import MapLegend from './MapLegend.vue'
import MapSurface from './MapSurface.vue'
import YearTimeline from './YearTimeline.vue'
import { atlasBoundaryFill, hasWebGL2, type AtlasLayer, type MapMode } from './atlas'
import { useAtlasLayers } from './useAtlasLayers'
import '../analysis/research.css'

const props = defineProps<{ overview?: boolean }>()
const route = useRoute()
const router = useRouter()
const catalog = useCatalogHeadStore()
const historyPage = ref(1)
const { data: history, loading: findingRuns, problem: historyProblem, reload } = useAnalysisQuery((signal) => analysisApi.list({ page: historyPage.value, status: 'succeeded' }, signal))
const recent = computed(() => history.value?.results.filter((entry) => entry.status === 'succeeded') ?? [])
const fallback = computed(() => recent.value[0]?.run_id ?? null)
const { selection, run, result, loading, problem, linkProblem, pick, openRun, refresh } = useRunSelection(fallback)
const metric = computed(() => result.value?.metrics.find((item) => item.key === selection.metric))
const years = computed(() => result.value ? metricYears(result.value, metric.value) : [])
const webgl = hasWebGL2()
const mode = ref<MapMode>('2d')
const modeLabels: Record<MapMode, string> = { '3d': '3D 地球', '2d': '2D 地图', table: '结果表' }
const mapFailure = ref(''), reset = ref(0)
const requestedMap = computed(() => mode.value !== 'table' && !linkProblem.value && !problem.value)
const { province, city, area, provinces, cities, layer, names, loading: layerLoading, problem: layerProblem, reload: reloadLayer }
  = useAtlasLayers(result, () => selection.state, metric, requestedMap)
const thematic = ref(true)
const showCharts = ref(false)
const terrainEnabled = ref(false)
watch(() => route.query.view, (value) => {
  const requested: MapMode = value === '3d' ? '3d' : value === 'table' ? 'table' : '2d'
  const next: MapMode = requested === '3d' && !webgl ? '2d' : requested
  mode.value = next
  if (next !== '3d') terrainEnabled.value = false
  if (requested !== next) {
    mapFailure.value = '当前环境无法使用 WebGL 2，已回退到二维地图。'
    void router.replace({ query: { ...route.query, view: next }, hash: route.hash })
  }
}, { immediate: true })
const mapSnapshot = computed(() => result.value?.snapshot_id ?? null)
const { data: terrainCatalog, loading: terrainCatalogLoading, problem: terrainCatalogProblem, reload: reloadTerrainCatalog }
  = useAnalysisQuery((signal) => mapSnapshot.value ? catalogPage('terrain', { snapshot_id: mapSnapshot.value }, signal) : null)
const terrainItems = computed(() => terrainCatalog.value?.snapshot_id === mapSnapshot.value ? terrainCatalog.value.results : [])
const selectedTerrainId = ref<number | null>(null)
watch(() => `${mapSnapshot.value ?? ''}:${terrainItems.value.map((item) => item.surface_id).join(',')}`, () => {
  if (!terrainItems.value.some((item) => item.surface_id === selectedTerrainId.value)) {
    selectedTerrainId.value = terrainItems.value[0]?.surface_id ?? null
  }
  terrainEnabled.value = false
}, { immediate: true })
const { data: terrainGridData, loading: terrainGridLoading, problem: terrainGridProblem, reload: reloadTerrainGrid }
  = useAnalysisQuery((signal) => selectedTerrainId.value !== null && mapSnapshot.value !== null
    ? libraryApi.terrainGrid(selectedTerrainId.value, mapSnapshot.value, 257, signal) : null)
const terrainGrid = computed<TerrainGrid | null>(() => terrainGridData.value
  && terrainGridData.value.surface_id === selectedTerrainId.value
  && terrainGridData.value.snapshot_id === mapSnapshot.value ? terrainGridData.value : null)
const terrainItem = computed(() => terrainItems.value.find((item) => item.surface_id === selectedTerrainId.value))
const terrainAvailable = computed(() => mode.value === '3d' && terrainGrid.value !== null)
const terrainLabel = computed(() => terrainItem.value
  ? `${terrainItem.value.product} · ${terrainItem.value.vertical_unit} · ${terrainItem.value.vertical_datum}` : '')
const terrainStatus = computed(() => {
  if (mode.value !== '3d') return 'DEM 地形仅在 3D 地球模式下显示。'
  if (!mapSnapshot.value) return '先选择一项已发布运行。'
  if (terrainCatalogLoading.value) return '正在读取该运行固定快照中的 DEM 目录。'
  if (terrainCatalogProblem.value) return terrainCatalogProblem.value
  if (!terrainItems.value.length) return '该运行固定快照尚未导入 DEM；请在数据中心导入后再查看地形。'
  if (terrainGridLoading.value) return '正在生成有界 DEM 预览网格。'
  if (terrainGridProblem.value) return terrainGridProblem.value
  return terrainGrid.value ? 'DEM 已就绪。当前以相对起伏展示，不用于绝对高程测量。' : '请选择一份 DEM 数据。'
})
const countySearch = ref('')
const countyOptions = computed(() => {
  const term = countySearch.value.trim().toLocaleLowerCase()
  return (result.value?.region_codes ?? []).filter((code) => !term || code.includes(term) || (names.value[code] ?? '').toLocaleLowerCase().includes(term))
})
const countyLayer = computed(() => Boolean(area.value && metric.value))
// Hiding the thematic layer is display-only: the API data, tooltips and selection stay pinned.
const displayLayer = computed<AtlasLayer>(() => !countyLayer.value || thematic.value && !terrainEnabled.value ? layer.value : {
  type: 'FeatureCollection',
  features: layer.value.features.map((item) => ({ ...item, properties: { ...item.properties, fill: atlasBoundaryFill, height: 0 } })),
})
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
function chooseMode(next: MapMode) {
  if (next === '3d' && !webgl) return
  mapFailure.value = ''
  if (next !== '3d') terrainEnabled.value = false
  mode.value = next
  if (route.query.view !== next) void router.replace({ query: { ...route.query, view: next }, hash: route.hash })
}
function rendererFailed() {
  mapFailure.value = `${modeLabels[mode.value]}未能渲染，已切换到同一运行的结果表。可重试或选择其他视图。`
  mode.value = 'table'
  if (route.query.view !== 'table') void router.replace({ query: { ...route.query, view: 'table' }, hash: route.hash })
}
</script>

<template>
  <section class="geo-scene research-ui" aria-label="空间成果">
    <PageHeading v-if="!overview" kicker="SPATIAL ATLAS / 01" title="空间探索" description="默认以二维专题地图阅读区县格局，可切换三维地形与同源结果表。" />
    <header class="scene-title">
      <h2>{{ overview ? '最近空间成果' : '专题地图' }}</h2>
      <p v-if="result" class="research-ident">运行 #{{ result.run_id }} · 快照 #{{ result.snapshot_id }} · 边界 #{{ result.boundary_edition_id }} · {{ result.method_version }}</p>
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
          <RouterLink to="/data">前往数据中心</RouterLink>
          <RouterLink :to="{ path: '/analysis', query: resultQuery }">{{ result ? '查看任务与图表' : '进入分析实验室' }}</RouterLink>
          <RouterLink v-if="props.overview" :to="{ path: '/map', query: resultQuery }">打开专题地图</RouterLink>
        </details>
      </aside>
      <section class="research-panel viewport" aria-label="地图与结果">
        <div class="scene-toolbar">
          <div class="research-actions" role="group" aria-label="地图视图模式">
            <button v-for="(label, value) in modeLabels" :key="value" type="button" :data-map-mode="value" :aria-pressed="mode === value"
              :disabled="value === '3d' && !webgl" @click="chooseMode(value)">{{ label }}</button>
          </div>
          <div class="research-actions">
            <MapLayerDrawer v-if="result" v-model="thematic" v-model:terrain="terrainEnabled" :run="result" :visual="requestedMap" :county-layer="countyLayer"
              :terrain-available="terrainAvailable" :terrain-label="terrainLabel" :terrain-status="terrainStatus">
              <label v-if="requestedMap">省级范围 <select name="province" :value="province" @change="selectProvince(($event.target as HTMLSelectElement).value)">
                <option value="">全国视角</option><option v-for="item in provinces" :key="item.code" :value="item.code">{{ item.name }}</option>
              </select></label>
              <label v-if="terrainItems.length">DEM 数据 <select v-model.number="selectedTerrainId" name="terrain-surface">
                <option v-for="item in terrainItems" :key="item.surface_id" :value="item.surface_id">{{ item.product }} · {{ item.vintage || '未标注年份' }}</option>
              </select></label>
              <p v-if="terrainGridProblem" class="research-warning" role="alert">{{ terrainGridProblem }} <button type="button" @click="reloadTerrainGrid">重试 DEM</button></p>
              <p v-else-if="terrainCatalogProblem" class="research-warning" role="alert">{{ terrainCatalogProblem }} <button type="button" @click="reloadTerrainCatalog">重试目录</button></p>
              <label v-if="requestedMap && cities.length">市级范围 <select name="city" :value="city" @change="selectCity(($event.target as HTMLSelectElement).value)">
                <option value="">省内全部</option><option v-for="item in cities" :key="item.code" :value="item.code">{{ item.name }}</option>
              </select></label>
            </MapLayerDrawer>
            <button v-if="requestedMap" type="button" @click="reset++">重置视角</button>
          </div>
        </div>
        <p v-if="mapFailure" class="research-warning scene-message" role="alert">{{ mapFailure }}</p>
        <p v-else-if="!webgl && mode !== 'table'" class="scene-message" role="status">当前环境无法使用 WebGL 2，三维地球不可用；二维地图仍可使用。</p>
        <p v-if="linkProblem || problem" class="research-warning scene-message" role="alert">{{ linkProblem || problem }} <button v-if="problem" type="button" @click="refresh">重试</button></p>
        <p v-else-if="loading || findingRuns && !result" class="scene-message" role="status">正在读取运行…</p>
        <p v-else-if="run && !result" class="scene-message">该运行尚未发布结果。请在数据分析室查看进度。</p>
        <p v-else-if="!result" class="scene-message">当前没有已发布的运行。请先导入资料并执行专题任务。</p>
        <div v-if="result" class="research-controls scene-filters">
          <label>指标 <select name="metric" :value="selection.metric" @change="pick({ metric: ($event.target as HTMLSelectElement).value })">
            <option v-for="item in result.metrics" :key="item.key" :value="item.key">{{ item.label }}（{{ item.unit }}）</option>
          </select></label>
          <label>区县检索 <input v-model="countySearch" type="search" placeholder="区划代码或已加载名称" /></label>
          <label>定位区县 <select name="county-focus" :value="selection.regionCode ?? ''" @change="pick({ regionCode: ($event.target as HTMLSelectElement).value || null })">
            <option value="">未选择区县</option>
            <option v-if="selection.regionCode && !countyOptions.includes(selection.regionCode)" :value="selection.regionCode">{{ names[selection.regionCode] || selection.regionCode }}</option>
            <option v-for="code in countyOptions" :key="code" :value="code">{{ names[code] ? names[code] + ' · ' : '' }}{{ code }}</option>
          </select></label>
          <button v-if="!overview && result.artifacts?.charts" type="button" :aria-expanded="showCharts" data-action="map-charts" @click="showCharts = !showCharts">{{ showCharts ? '收起联动图表' : '打开联动图表' }}</button>
          <p v-if="requestedMap" class="research-muted scene-scope">行政范围与图层在「图层与范围」中设置。</p>
        </div>
        <template v-if="requestedMap && mode !== 'table'">
          <MapSurface :key="mode" :mode="mode" :layer="displayLayer" :area="area" :county="selection.regionCode" :reset="reset"
            :terrain="terrainEnabled ? terrainGrid : null" @failed="rendererFailed" @pick="pickFeature" />
          <p v-if="layerLoading" class="scene-message" role="status">正在读取固定边界与县级结果…</p>
          <p v-else-if="layerProblem" class="research-warning scene-message" role="alert">{{ layerProblem }} <button type="button" data-action="retry-map-data" @click="reloadLayer">重试地图数据</button></p>
          <p v-else-if="result && !layer.features.length" class="research-muted scene-message">{{ area ? '所选范围没有可显示的几何。' : '没有可绘制的省级边界；可从省级范围加载区县。' }}</p>
          <p class="research-muted scene-message">{{ terrainEnabled ? 'DEM：' + terrainLabel + '。按最小有效高程归零后显示相对起伏；垂直基准 ' + (terrainGrid?.vertical_datum ?? '') + ' 未转换，不能用于绝对高程测量。' : '边界来自固定资料快照，无在线底图。' + (mode === '3d' ? '柱高是指标绝对量的有上限编码，不是楼高或地形高程。' : '填色使用同运行、同指标色阶。') }}</p>
        </template>
        <template v-if="result && metric">
          <YearTimeline :years="years" :year="selection.year" @change="pick({ year: $event })" />
          <MapLegend v-if="thematic && requestedMap && !terrainEnabled" :metric="metric" />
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
    <div v-if="result && (overview || (showCharts && result.artifacts?.charts))" class="research-panel scene-charts">
      <h2>同一运行的研究图表</h2>
      <ResultCharts :key="result.run_id" :run="result" :focus="selection.state" :names="names" @pick="pick" />
    </div>
  </section>
</template>

<style scoped>
.geo-scene { min-width: 0; }
.scene-title { width: fit-content; max-width: 100%; margin-top: .3rem; }
.scene-title h2 { margin: 0; font-size: 1.2rem; }
.scene-title p { margin: .35rem 0 0; }
.scene-grid { display: grid; grid-template-columns: minmax(10rem, 13rem) minmax(0, 1fr) minmax(10rem, 13rem); gap: .65rem; margin-top: .75rem; align-items: start; }
.scene-side details > a { display: block; margin-top: .7rem; }
.scene-toolbar, .scene-filters { padding: .55rem .75rem; }
.scene-filters input, .scene-filters select { width: min(100%, 16rem); }
.scene-side { border-top: 2px solid var(--brand-500); }
.scene-toolbar { display: flex; gap: .5rem; justify-content: space-between; align-items: center; flex-wrap: wrap; background: var(--surface-field); border-radius: var(--radius-lg) var(--radius-lg) 0 0; }
.scene-toolbar button[aria-pressed="true"] { background: var(--surface-selected); border-color: var(--brand-500); color: var(--text-brand); font-weight: 650; }
.scene-message { margin: .55rem .65rem; overflow-wrap: anywhere; }
.scene-scope { margin: 0; align-self: center; font-size: .82rem; }
.research-ui .viewport { padding: 0; }
.result-access { padding: .65rem; border-top: 1px solid var(--line); }
.run-picker { display: grid; gap: .4rem; margin: .6rem 0; }
.run-picker select { max-width: 100%; }
.scene-charts { margin-top: var(--space-sm); }
summary { cursor: pointer; font-weight: 650; }
@media (max-width: 70rem) { .scene-grid { grid-template-columns: minmax(10rem, 13rem) minmax(0, 1fr); } .scene-side:last-child { grid-column: 2; } }
@media (max-width: 48rem) { .scene-grid { grid-template-columns: minmax(0, 1fr); } .scene-side:last-child { grid-column: auto; } }
</style>
