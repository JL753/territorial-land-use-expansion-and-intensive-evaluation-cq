import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, disposePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { normalizedYear, nextYear, useSelectionStore } from '../stores/selection'
import type { Metric } from '../api/analysis'
const loadMapStyle = import.meta.glob<{ metricStyle: (metric: Metric, value: number | null) => { fill: string; height: number } }>(
  '../components/map/metricStyle.ts',
)['../components/map/metricStyle.ts']
import MapPage from '../views/MapPage.vue'

afterEach(() => vi.unstubAllGlobals())

it('steps through observed years only and defaults to the latest valid year', () => {
  expect(nextYear(2015, [2022, 2015, 2020, 2020])).toBe(2020)
  expect(nextYear(2022, [2015, 2020, 2022])).toBe(2015)
  expect(normalizedYear(2016, [2015, 2020, 2022])).toBe(2022)
  expect(normalizedYear(2016, [])).toBeNull()
})

const run = {
  run_id: 17, snapshot_id: 4, kind: 'expansion', status: 'succeeded', title: '扩张检验',
  available_years: [2015, 2020, 2022], method_version: 'expansion-v1',
  boundary_edition_id: 5, region_codes: ['500101', '500102'], parameters: {},
  metrics: [{ key: 'net_area_km2', label: '净增面积', years: [2020, 2022], unit: 'km²', min: -1, max: 2 }],
  freshness: { status: 'same', reason: '输入一致' },
}

it('normalizes the pinned result year against the selected metric, not merely the input years', () => {
  const pinia = createPinia()
  try {
    const selection = useSelectionStore(pinia)
    const scope = { ...run, status: 'succeeded' as const, metrics: [
      ...run.metrics,
      { key: 'target_area_km2', label: '单期面积', years: [2015, 2020, 2022], unit: 'km²', min: 0, max: 1 },
    ] }
    expect(selection.applyRun(scope, { metric: 'net_area_km2', year: 2015, regionCode: '500102' })).toBe(true)
    expect(selection.state).toMatchObject({ year: 2022, metric: 'net_area_km2', regionCode: '500102' })
    selection.applyRun(scope, { metric: 'target_area_km2', year: 2015 })
    expect(selection.state).toMatchObject({ year: 2015, metric: 'target_area_km2', regionCode: '500102' })
  } finally { disposePinia(pinia) }
})

it('keeps missing areas flat, uses sign for color, and caps metric extrusion', async () => {
  expect(loadMapStyle).toBeDefined()
  const { metricStyle } = await loadMapStyle()
  const metric = run.metrics[0]
  const missing = metricStyle(metric, null)
  const zero = metricStyle(metric, 0)
  expect(missing.height).toBe(0)
  expect(zero.height).toBe(0)
  expect(missing.fill).not.toBe(zero.fill)
  expect(metricStyle(metric, -1).fill).not.toBe(metricStyle(metric, 1).fill)
  expect(metricStyle(metric, 1).height).toBe(metricStyle(metric, -1).height)
  expect(metricStyle(metric, 2).height).toBe(metricStyle(metric, 200).height)
})

it('opens a fixed historical run without WebGL, keeps null distinct from zero, and links a table county', async () => {
  const fetchApi = vi.fn(async (request: Request) => {
    const url = new URL(request.url)
    switch (url.pathname) {
      case '/api/v1/analysis/runs': return Response.json({ count: 1, next: null, results: [run] })
      case '/api/v1/analysis/runs/17': return Response.json(run)
      case '/api/v1/analysis/runs/17/rows': {
        if (!url.searchParams.has('region_code')) expect(url.searchParams.get('year')).toBe('2022')
        expect(url.searchParams.get('metric')).toBe('net_area_km2')
        const region = url.searchParams.get('region_code')
        const results = [null, 0].map((value, index) => ({
          region_code: run.region_codes[index], year: 2022, start_year: 2020,
          metric: 'net_area_km2', value, unit: 'km²', evidence_key: `source-${index}`,
        })).filter((row) => !region || row.region_code === region)
        return Response.json({ count: results.length, next: null, results })
      }
      case '/api/v1/analysis/runs/17/evidence':
        expect(url.searchParams.get('evidence_key')).toBe('source-1')
        return Response.json({ run_id: 17, snapshot_id: 4, method_version: 'expansion-v1', evidence_key: 'source-1',
          inputs: [], links: [], details: { example: '固定输入' } })
      case '/api/v1/regions': return Response.json({ type: 'FeatureCollection', count: 0, next: null, features: [],
        snapshot_id: 4, boundary_edition_id: 5, province_options: [] })
      case '/api/v1/analysis/runs/17/map': return Response.json({ type: 'FeatureCollection', count: 0, next: null, features: [],
        run_id: 17, snapshot_id: 4, boundary_edition_id: 5, year: 2022, metric: 'net_area_km2' })
      default: throw new Error(`Unexpected path: ${url.pathname}`)
    }
  })
  vi.stubGlobal('fetch', fetchApi)
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/map', component: MapPage }] })
  await router.push('/map?run_id=17&snapshot_id=4&year=2016&region_code=999999')
  const pinia = createPinia()
  const page = mount(MapPage, { global: { plugins: [pinia, router] } })
  try {
    await flushPromises()
    expect(page.text()).toContain('WebGL')
    expect(page.get('[data-map-mode="table"]').text()).toContain('结果表')
    expect(page.find('[data-map-renderer]').exists()).toBe(false)
    expect(page.find('select[name="year"] option[value="2015"]').exists()).toBe(false)
    expect(page.get('tr:has([data-region="500101"])').text()).toContain('缺测')
    expect(page.get('tr:has([data-region="500102"])').text()).toContain('0')
    expect(router.currentRoute.value.query).toMatchObject({ run_id: '17', snapshot_id: '4', year: '2022' })
    expect(router.currentRoute.value.query.region_code).toBeUndefined()
    await page.get('[data-region="500102"]').trigger('click')
    await flushPromises()
    expect(useSelectionStore(pinia).regionCode).toBe('500102')
    expect(router.currentRoute.value.query.region_code).toBe('500102')
    await page.get('[data-action="show-evidence"]').trigger('click')
    await flushPromises()
    expect(page.get('[aria-label="来源证据"]').text()).toContain('固定输入')
    expect(fetchApi.mock.calls.some(([request]) => new URL(request.url).pathname.endsWith('/map'))).toBe(false)
  } finally {
    page.unmount()
    disposePinia(pinia)
  }
})
