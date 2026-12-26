import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, disposePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { RendererEvents } from '../components/map/atlas'
import MapPage from '../views/MapPage.vue'

const mocks = vi.hoisted(() => ({
  cesium: { calls: 0, update: [] as unknown[][], events: null as RendererEvents | null },
  maplibre: { calls: 0, update: [] as unknown[][], events: null as RendererEvents | null },
}))
vi.mock('@/components/map/cesiumScene', () => ({
  createCesiumScene: (_container: HTMLElement, events: RendererEvents) => {
    mocks.cesium.calls++; mocks.cesium.events = events
    return { update: (layer: unknown) => { mocks.cesium.update.push([layer]) }, fit: () => {}, resize: () => {}, destroy: () => {} }
  },
}))
vi.mock('@/components/map/mapLibreScene', () => ({
  createMapLibreScene: (_container: HTMLElement, events: RendererEvents) => {
    mocks.maplibre.calls++; mocks.maplibre.events = events
    return { update: (layer: unknown) => { mocks.maplibre.update.push([layer]) }, fit: () => {}, resize: () => {}, destroy: () => {} }
  },
}))

const run = {
  run_id: 17, job_id: 'job-1', snapshot_id: 4, kind: 'expansion', title: '扩张检验', status: 'succeeded',
  stage: 'publish', completed: 1, total: 1, error: null, created_at: '2026-01-01T00:00:00Z',
  method_version: 'expansion-v1', boundary_edition_id: 5, region_codes: ['500101', '500102'],
  parameters: {}, available_years: [2015, 2020, 2022], quality: {}, artifacts: {}, freshness: null,
  metrics: [
    { key: 'net_area_km2', label: '净增面积', years: [2020, 2022], unit: 'km²', min: -1, max: 2 },
    { key: 'target_area_km2', label: '单期面积', years: [2015, 2020, 2022], unit: 'km²', min: 0, max: 4 },
  ],
}
const emptyMap = { type: 'FeatureCollection', count: 0, next: null, features: [],
  run_id: 17, snapshot_id: 4, boundary_edition_id: 5, year: 2022, metric: 'net_area_km2' }
const emptyRegions = { type: 'FeatureCollection', count: 0, next: null, features: [], snapshot_id: 4, boundary_edition_id: 5, province_options: [] }
const square = (lon: number, lat: number) => ({ type: 'Polygon', coordinates: [[[lon, lat], [lon + .05, lat], [lon + .05, lat + .05], [lon, lat + .05], [lon, lat]]] })
const countyMap = { ...emptyMap, count: 2, features: [
  { type: 'Feature', geometry: square(106.5, 29.5), properties: { region_code: '500101', name: '合成县1', level: 'county', parent_code: '500100', year: 2022, start_year: 2020, metric: 'net_area_km2', value: null, unit: 'km²', evidence_key: 'e1' } },
  { type: 'Feature', geometry: square(106.6, 29.6), properties: { region_code: '500102', name: '合成县2', level: 'county', parent_code: '500100', year: 2022, start_year: 2020, metric: 'net_area_km2', value: 0.0009, unit: 'km²', evidence_key: 'e2' } },
] }
const provinceRegions = { ...emptyRegions, province_options: [{ region_code: '500000', name: '重庆市', has_geometry: true }] }

type Handler = (url: URL) => Response
function setup(handlers: { map?: Handler; regions?: Handler } = {}) {
  const calls: string[] = []
  const fetchApi = vi.fn(async (request: Request) => {
    const url = new URL(request.url)
    calls.push(`${url.pathname}${url.search}`)
    switch (url.pathname) {
      case '/api/v1/analysis/runs': return Response.json({ count: 1, next: null, results: [run] })
      case '/api/v1/analysis/runs/17': return Response.json(run)
      case '/api/v1/analysis/runs/17/rows': return Response.json({ count: 1, next: null, results: [
        { region_code: '500101', year: 2022, start_year: 2020, metric: 'net_area_km2', value: null, unit: 'km²', evidence_key: 'e1' },
      ] })
      case '/api/v1/analysis/runs/17/map': return handlers.map?.(url) ?? Response.json(emptyMap)
      case '/api/v1/regions': return handlers.regions?.(url) ?? Response.json(emptyRegions)
      default: throw new Error(`Unexpected: ${url.pathname}`)
    }
  })
  vi.stubGlobal('fetch', fetchApi)
  return { fetchApi, calls }
}

const originalGetContext = HTMLCanvasElement.prototype.getContext
function stubWebGL() {
  vi.stubGlobal('WebGL2RenderingContext', class {})
  HTMLCanvasElement.prototype.getContext = function (id: string) {
    if (id === 'webgl2') return { isContextLost: () => false, getExtension: () => ({ loseContext() {} }) }
    throw new Error('Not implemented')
  } as unknown as typeof HTMLCanvasElement.prototype.getContext
}
afterEach(() => {
  HTMLCanvasElement.prototype.getContext = originalGetContext
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

async function openMap(handlers?: Parameters<typeof setup>[0], path = '/map?run_id=17&snapshot_id=4&view=3d') {
  const { calls } = setup(handlers)
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/map', component: MapPage }, { path: '/data', component: { template: '<p>数据</p>' } }, { path: '/analysis', component: { template: '<p>分析</p>' } },
  ] })
  await router.push(path)
  const pinia = createPinia()
  const page = mount(MapPage, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return { page, router, calls, close: () => { page.unmount(); disposePinia(pinia) } }
}

it('defaults to the 2D map and persists view changes in the URL', async () => {
  const before = mocks.maplibre.calls
  const { page, router, close } = await openMap({}, '/map?run_id=17&snapshot_id=4')
  try {
    expect(page.get('[data-map-mode="2d"]').attributes('aria-pressed')).toBe('true')
    expect(page.get('[data-map-mode="3d"]').attributes('aria-pressed')).toBe('false')
    expect(page.get('[data-map-mode="3d"]').attributes('disabled')).toBeDefined()
    expect(page.get('[data-map-mode="2d"]').attributes('disabled')).toBeUndefined()
    await vi.waitFor(() => expect(mocks.maplibre.calls).toBeGreaterThan(before))
    await page.get('[data-map-mode="table"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.view).toBe('table')
    await page.get('[data-map-mode="2d"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.view).toBe('2d')
    expect(page.get('[data-map-mode="2d"]').attributes('aria-pressed')).toBe('true')
  } finally { close() }
})

it('downgrades a deep-linked 3D view to the available 2D map when WebGL 2 is missing', async () => {
  const { page, router, close } = await openMap({}, '/map?run_id=17&snapshot_id=4&view=3d')
  try {
    await flushPromises()
    expect(page.get('[data-map-mode="2d"]').attributes('aria-pressed')).toBe('true')
    expect(page.get('[data-map-mode="3d"]').attributes('disabled')).toBeDefined()
    expect(router.currentRoute.value.query.view).toBe('2d')
    expect(page.text()).toContain('已回退到二维地图')
  } finally { close() }
})

it('offers WebGL views and falls back to the same-run table when the renderer fails', async () => {
  stubWebGL()
  const { page, close } = await openMap()
  try {
    expect(page.get('[data-map-mode="3d"]').attributes('aria-pressed')).toBe('true')
    expect(page.find('[data-map-renderer="3d"]').exists()).toBe(true)
    // The renderer is a lazy dynamic import; wait for it instead of assuming one microtask.
    await vi.waitFor(() => expect(mocks.cesium.calls).toBeGreaterThan(0))
    mocks.cesium.events?.failed()
    await flushPromises()
    expect(page.get('[data-map-mode="table"]').attributes('aria-pressed')).toBe('true')
    expect(page.text()).toContain('未能渲染，已切换到同一运行的结果表')
    expect(page.find('[data-map-renderer]').exists()).toBe(false)
    expect(page.find('[role="region"][aria-label="分析结果表"]').exists()).toBe(true)
  } finally { close() }
})

it('drills into a province, keeps one county layer across 2D and table, and preserves the selection', async () => {
  stubWebGL()
  const { page, close } = await openMap({ regions: () => Response.json(provinceRegions), map: () => Response.json(countyMap) })
  try {
    await page.get('select[name="metric"]').setValue('net_area_km2')
    await page.get('select[name="province"]').setValue('500000')
    await flushPromises()
    await vi.waitFor(() => expect(mocks.cesium.update.at(-1)?.[0]).toBeDefined())
    const last3d = mocks.cesium.update.at(-1)?.[0] as { features: { properties: Record<string, unknown> }[] }
    expect(last3d.features).toHaveLength(2)
    expect(last3d.features.map((item) => item.properties.tooltip)).toEqual([
      expect.stringContaining('缺测'), expect.stringContaining('0.0009')])
    await page.get('[data-map-mode="2d"]').trigger('click')
    await flushPromises()
    expect(mocks.maplibre.calls).toBeGreaterThan(0)
    const layer = mocks.maplibre.update.at(-1)?.[0] as { features: { properties: Record<string, unknown> }[] }
    expect(layer.features).toHaveLength(2)
    expect(layer.features[0].properties.fill).toBeTypeOf('string')
    await page.get('[data-map-mode="table"]').trigger('click')
    await flushPromises()
    expect(page.find('[data-map-renderer]').exists()).toBe(false)
    expect(page.get('[data-map-mode="table"]').attributes('aria-pressed')).toBe('true')
    const detail = page.get('details')
    await detail.get('summary').trigger('click')
    expect(page.find('[role="region"][aria-label="分析结果表"]').exists()).toBe(true)
  } finally { close() }
})

it('lets the layer drawer show pinned boundaries without changing the selected metric or reloading data', async () => {
  stubWebGL()
  const descriptors = Object.getOwnPropertyDescriptors(HTMLDialogElement.prototype)
  Object.defineProperties(HTMLDialogElement.prototype, {
    showModal: { configurable: true, value(this: HTMLDialogElement) { this.open = true } },
    close: { configurable: true, value(this: HTMLDialogElement) { this.open = false } },
  })
  const { page, calls, router, close } = await openMap({ map: () => Response.json(countyMap) }, '/map?run_id=17&snapshot_id=4&region_code=500102&view=3d')
  try {
    await vi.dynamicImportSettled()
    const latestLayer = () => mocks.cesium.update.at(-1)?.[0] as { features: { properties: { height: number; tooltip: string } }[] }
    await vi.waitFor(() => expect(latestLayer()?.features).toHaveLength(2))
    expect(latestLayer().features[1].properties.height).toBeGreaterThan(0)
    const before = [...calls]
    await page.get('[data-action="map-layer-drawer"]').trigger('click')
    const drawer = page.get('dialog[open]')
    expect(drawer.text()).toContain('边界 #5')
    expect(drawer.text()).toContain('快照 #4')
    expect(drawer.text()).toContain('不加载在线底图')
    await drawer.get('input[name="thematic-layer"]').setValue(false)
    expect(latestLayer().features[1].properties).toMatchObject({ height: 0, tooltip: expect.stringContaining('0.0009') })
    expect(page.find('[aria-label="统一指标图例"]').exists()).toBe(false)
    expect(router.currentRoute.value.query).toMatchObject({ run_id: '17', snapshot_id: '4', metric: 'net_area_km2', region_code: '500102' })
    expect(calls).toEqual(before)
    await drawer.get('input[name="thematic-layer"]').setValue(true)
    expect(latestLayer().features[1].properties.height).toBeGreaterThan(0)
    expect(page.find('[aria-label="统一指标图例"]').exists()).toBe(true)
  } finally {
    close()
    for (const key of ['showModal', 'close']) {
      if (descriptors[key]) Object.defineProperty(HTMLDialogElement.prototype, key, descriptors[key])
      else Reflect.deleteProperty(HTMLDialogElement.prototype, key)
    }
  }
})

it('reports a mismatched map projection and retries into the pinned county layer', async () => {
  stubWebGL()
  let broken = true
  const { page, close } = await openMap({
    regions: () => Response.json(provinceRegions),
    map: () => broken ? Response.json({ ...countyMap, run_id: 999 }) : Response.json(countyMap),
  })
  try {
    await page.get('select[name="province"]').setValue('500000')
    await flushPromises()
    expect(page.text()).toContain('重试地图数据')
    broken = false
    await page.get('[data-action="retry-map-data"]').trigger('click')
    await flushPromises()
    await vi.waitFor(() => expect(mocks.cesium.update.at(-1)?.[0]).toBeDefined())
    const last = mocks.cesium.update.at(-1)?.[0] as { features: unknown[] }
    expect(last.features).toHaveLength(2)
  } finally { close() }
})

it('plays only the selected metric years and keeps the fixed legend bins', async () => {
  stubWebGL()
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const { page, calls, close } = await openMap()
  try {
    expect(page.find('select[name="year"] option[value="2015"]').exists()).toBe(false)
    await page.get('select[name="year"]').setValue('2020')
    await flushPromises()
    await page.get('[data-action="play-years"]').trigger('click')
    await vi.advanceTimersByTimeAsync(1900)
    await flushPromises()
    expect((page.get('select[name="year"]').element as HTMLSelectElement).value).toBe('2022')
    expect(calls.some((entry) => entry.includes('year=2022&metric=net_area_km2'))).toBe(true)
    const legend = page.get('[aria-label="统一指标图例"]').text()
    expect(legend).toContain('缺测')
    expect(legend).toContain('0')
    expect(legend).toContain('净增面积（km²）')
    expect(legend).toContain('固定运行色阶 · 各期共用')
  } finally { close() }
})
