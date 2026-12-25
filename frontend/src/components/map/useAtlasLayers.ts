import { computed, ref, watch, type Ref } from 'vue'
import { analysisApi, type MapFilters, type MapPage, type Metric, type RegionsPage, type Run } from '../../api/analysis'
import type { ResultSelection } from '../../stores/selection'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import { periodLabel, resultNumber } from '../analysis/resultText'
import { atlasBoundaryFill, emptyLayer, type AtlasFeature, type AtlasLayer } from './atlas'
import { metricStyle } from './metricStyle'

async function collectPages<P extends { next: number | null }>(load: (page: number) => Promise<P>, signal: AbortSignal): Promise<P[]> {
  const pages: P[] = []
  let page: number | null = 1
  while (page !== null) {
    signal.throwIfAborted()
    // Never follow response URLs or revisit a page on an invalid continuation.
    const result: P = await load(page)
    pages.push(result)
    if (result.next !== null && (!Number.isSafeInteger(result.next) || result.next <= page || pages.length >= 500)) {
      throw new Error('Invalid atlas pagination')
    }
    page = result.next
  }
  return pages
}

async function regions(run: Run, level: 'province' | 'city', signal: AbortSignal, parent?: string): Promise<RegionsPage[]> {
  return collectPages(async (page) => {
    const result = await analysisApi.regions({ snapshot_id: run.snapshot_id, boundary_edition_id: run.boundary_edition_id, level, parent, page }, signal)
    if (result.snapshot_id !== run.snapshot_id || result.boundary_edition_id !== run.boundary_edition_id) throw new Error('Unmatched boundary edition')
    return result
  }, signal)
}

export async function counties(run: Run, filters: MapFilters, signal: AbortSignal): Promise<MapPage[]> {
  return collectPages(async (page) => {
    const result = await analysisApi.map(run.run_id, { ...filters, page }, signal)
    if (result.run_id !== run.run_id || result.snapshot_id !== run.snapshot_id || result.boundary_edition_id !== run.boundary_edition_id
      || result.year !== filters.year || result.metric !== filters.metric) throw new Error('Unmatched map projection')
    return result
  }, signal)
}

export function useAtlasLayers(run: Ref<Run | null>, focus: () => ResultSelection, metric: Ref<Metric | undefined>, visual: Ref<boolean>) {
  const province = ref(''), city = ref('')
  const provinceCodes = computed(() => new Set((run.value?.region_codes ?? []).map((code) => `${code.slice(0, 2)}0000`)))
  watch(() => run.value?.run_id, () => {
    province.value = provinceCodes.value.size === 1 ? [...provinceCodes.value][0] ?? '' : ''
    city.value = ''
  }, { immediate: true })
  watch(() => [run.value?.run_id, focus().regionCode] as const, ([id, county]) => {
    if (!id || !county || focus().runId !== id) return
    const parent = `${county.slice(0, 2)}0000`
    if (province.value !== parent) { province.value = parent; city.value = '' }
    if (city.value && !county.startsWith(city.value.slice(0, 4))) city.value = ''
  }, { immediate: true })
  const area = computed(() => city.value || province.value)
  const provinceQuery = useAnalysisQuery((signal) => run.value && visual.value ? regions(run.value, 'province', signal) : null)
  const cityQuery = useAnalysisQuery((signal) => run.value && visual.value && province.value
    ? regions(run.value, 'city', signal, province.value) : null)
  const countyQuery = useAnalysisQuery((signal) => {
    const current = run.value, { year, runId } = focus(), key = metric.value?.key
    return visual.value && current && runId === current.run_id && area.value && year !== null && key
      ? counties(current, { parent: area.value, year, metric: key }, signal) : null
  })
  const provinces = computed(() => {
    const options = new Map<string, string>()
    for (const code of provinceCodes.value) options.set(code, code)
    for (const page of provinceQuery.data.value ?? []) {
      for (const item of page.province_options) if (options.has(item.region_code)) options.set(item.region_code, item.name)
      for (const { properties } of page.features) if (options.has(properties.region_code)) options.set(properties.region_code, properties.name)
    }
    return [...options].sort(([a], [b]) => a.localeCompare(b)).map(([code, name]) => ({ code, name }))
  })
  const cities = computed(() => (cityQuery.data.value ?? []).flatMap((page) => page.features)
    .filter(({ properties }) => run.value?.region_codes.some((code) => code.startsWith(properties.region_code.slice(0, 4))))
    .map(({ properties }) => ({ code: properties.region_code, name: properties.name })))
  const outlines = computed(() => (provinceQuery.data.value ?? []).flatMap((page) => page.features)
    .filter((item) => provinceCodes.value.has(item.properties.region_code)))
  const locality = computed(() => (countyQuery.data.value ?? []).flatMap((page) => page.features))
  const names = computed(() => Object.fromEntries(locality.value.map(({ properties }) => [properties.region_code, properties.name])))
  const layer = computed<AtlasLayer>(() => {
    const current = metric.value, selected = focus().regionCode
    const features: AtlasFeature[] = area.value ? locality.value.map((item) => {
      const p = item.properties, style = current ? metricStyle(current, p.value) : { fill: '#28394b', height: 0 }
      return { ...item, properties: { region_code: p.region_code, name: p.name, level: p.level, fill: style.fill,
        height: style.height, selected: p.region_code === selected,
        tooltip: `${p.name} · ${p.region_code}\n${periodLabel(p.year, p.start_year)} · ${resultNumber(p.value)}${p.value === null ? '' : ` ${p.unit}`}` } }
    }) : outlines.value.map((item) => ({ ...item, properties: { region_code: item.properties.region_code, name: item.properties.name,
      level: item.properties.level, fill: atlasBoundaryFill, height: 0, selected: false, tooltip: `${item.properties.name} · 点击查看所属区县` } }))
    return features.length ? { type: 'FeatureCollection', features } : emptyLayer
  })
  const loading = computed(() => provinceQuery.loading.value || cityQuery.loading.value || countyQuery.loading.value)
  const problem = computed(() => provinceQuery.problem.value || cityQuery.problem.value || countyQuery.problem.value)
  function reload() {
    if (provinceQuery.problem.value) provinceQuery.reload()
    if (cityQuery.problem.value) cityQuery.reload()
    if (countyQuery.problem.value) countyQuery.reload()
  }
  return { province, city, area, provinces, cities, layer, names, loading, problem, reload }
}
