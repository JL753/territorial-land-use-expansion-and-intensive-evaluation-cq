import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, disposePinia } from 'pinia'
import { createMemoryHistory } from 'vue-router'
import App from '../App.vue'
import type { Charts, Run } from '../api/analysis'
import { createAppRouter } from '../router'
import { useSelectionStore } from '../stores/selection'

const run: Run = {
  run_id: 42, job_id: 'report-fixture', kind: 'expansion', status: 'succeeded', title: '固定运行夹具', snapshot_id: 11,
  method_version: 'expansion-v1', boundary_edition_id: 8, available_years: [2015, 2020], region_codes: ['500101', '500102'],
  artifacts: { csv: 'fixture', geojson: 'fixture', report: 'fixture', charts: 'fixture' }, quality: { exclusions: [] },
  parameters: {}, stage: 'publish', completed: 1, total: 1, error: null, created_at: '2026-12-12T00:00:00Z', freshness: null,
  metrics: [
    { key: 'target_area_km2', label: '单期面积', years: [2015, 2020], unit: 'km²', min: 0, max: 0.0045 },
    { key: 'net_area_km2', label: '净扩张', years: [2020], unit: 'km²', min: 0.0018, max: 0.0018 },
  ],
}
const charts: Charts = {
  run_id: 42, snapshot_id: 11,
  series: [
    { region_code: '500101', year: 2020, start_year: 2015, metric: 'net_area_km2', value: 0.0018, unit: 'km²', evidence_key: 'a'.repeat(64) },
    { region_code: '500102', year: 2015, start_year: null, metric: 'target_area_km2', value: 0.0045, unit: 'km²', evidence_key: 'b'.repeat(64) },
  ],
  ranking: [], transitions: [], scatter: [], sensitivity: null, association: null, groups: [],
}


const comparisonRunA: Run = {
  ...run,
  region_codes: ['500101', '500102', '500103'],
  parameters: { product: 'IO', legend_digest: 'legend-1', built_class: 1, stock_only: false, minimum_coverage: 0.95 },
}
const comparisonRunB: Run = {
  ...comparisonRunA,
  run_id: 43,
  title: '扩张方案 B',
  region_codes: ['500101', '500102', '500103'],
}
function stubComparisonReports() {
  const calls: URL[] = []
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    const url = new URL(request.url)
    calls.push(url)
    if (url.pathname === '/api/v1/auth/session') return Response.json({ authenticated: true, username: '研究员', csrf_token: 'fixture' })
    if (url.pathname === '/api/v1/library/current') return Response.json({ snapshot_id: 99, revision: 6 })
    if (url.pathname === '/api/v1/analysis/runs') return Response.json({ count: 2, next: null, results: [comparisonRunA, comparisonRunB] })
    if (url.pathname === '/api/v1/analysis/runs/42') return Response.json(comparisonRunA)
    if (url.pathname === '/api/v1/analysis/runs/43') return Response.json(comparisonRunB)
    if (url.pathname === '/api/v1/analysis/runs/42/rows') return Response.json({ count: 2, next: null, results: [
      { region_code: '500101', year: 2020, start_year: 2015, metric: 'target_area_km2', value: 1.5, unit: 'km²', evidence_key: 'a'.repeat(64) },
      { region_code: '500102', year: 2020, start_year: 2015, metric: 'target_area_km2', value: 2, unit: 'km²', evidence_key: 'b'.repeat(64) },
    ] })
    if (url.pathname === '/api/v1/analysis/runs/43/rows') return Response.json({ count: 2, next: null, results: [
      { region_code: '500101', year: 2020, start_year: 2015, metric: 'target_area_km2', value: 2, unit: 'km²', evidence_key: 'c'.repeat(64) },
      { region_code: '500102', year: 2020, start_year: 2015, metric: 'target_area_km2', value: 2.5, unit: 'km²', evidence_key: 'd'.repeat(64) },
    ] })
    throw new Error(`Unexpected request: ${url.pathname}`)
  }))
  return calls
}

function stubReports(readCharts: (url: URL) => Charts = () => charts) {
  const calls: URL[] = []
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    const url = new URL(request.url)
    calls.push(url)
    if (url.pathname === '/api/v1/auth/session') return Response.json({ authenticated: true, username: '研究员', csrf_token: 'fixture' })
    if (url.pathname === '/api/v1/library/current') return Response.json({ snapshot_id: 99, revision: 6 })
    if (url.pathname === '/api/v1/analysis/runs') return Response.json({ count: 1, next: null, results: [run] })
    if (url.pathname === '/api/v1/analysis/runs/42/export/report') return new Response('# 固定快照 11', { headers: { 'Content-Type': 'text/markdown' } })
    if (url.pathname === '/api/v1/analysis/runs/42/charts') return Response.json(readCharts(url))
    throw new Error(`Unexpected request: ${url.pathname}`)
  }))
  return calls
}

afterEach(() => { vi.unstubAllGlobals() })

it('gates a report deep link while anonymous', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({ authenticated: false, username: null, csrf_token: 'fixture' })))
  const pinia = createPinia()
  const router = createAppRouter(createMemoryHistory())
  const app = mount(App, { global: { plugins: [pinia, router] } })
  try {
    expect(router.getRoutes().some((entry) => entry.name === 'reports' && !entry.meta.public)).toBe(true)
    await router.push('/reports')
    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query.next).toBe('/reports')
  } finally { app.unmount(); disposePinia(pinia) }
})

it('lists and previews only fixed, published reports and preserves the registered download URLs', async () => {
  const calls = stubReports()
  const pinia = createPinia()
  const router = createAppRouter(createMemoryHistory())
  const app = mount(App, { global: { plugins: [pinia, router] } })
  try {
    await router.push('/reports')
    await flushPromises()
    const row = app.get('[data-report-run="42"]')
    expect(row.text()).toContain('快照 #11')
    expect(row.text()).not.toContain('快照 #99')
    expect(calls.some((url) => url.searchParams.get('status') === 'succeeded')).toBe(true)
    await row.get('button[data-action="report-details"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.run_id).toBe('42')
    const cover = row.get('[data-report-cover]')
    expect(cover.text()).toContain('固定运行夹具')
    expect(cover.text()).toContain('快照 #11')
    expect(cover.text()).toContain('expansion-v1')
    expect(calls.some((url) => url.pathname.endsWith('/charts'))).toBe(false)
    await row.get('button[data-action="report-charts"]').trigger('click')
    // The ECharts chunk is imported on demand; await it before checking HTTP results.
    await vi.dynamicImportSettled()
    await vi.waitFor(() => expect(row.get('table[aria-label="趋势表格视图"]').text()).toContain('0.0018 km²'))
    const map = new URL(row.get('[data-action="open-result-map"]').attributes('href')!, location.origin)
    expect(map.searchParams.get('snapshot_id')).toBe('11')
    expect(map.searchParams.get('run_id')).toBe('42')
    await row.get('button[data-action="preview-report"]').trigger('click')
    await flushPromises()
    expect(row.get('pre').text()).toContain('固定快照 11')
    expect(row.get('[data-export="csv"]').attributes('href')).toMatch(/\/42\/export\/csv$/)
    expect(row.get('[data-export="zip"]').attributes('href')).toMatch(/\/42\/export\/zip$/)
    await app.get('input[name="year"]').setValue('2020')
    await app.get('form[aria-label="报告筛选"]').trigger('submit')
    await flushPromises()
    expect(calls.some((url) => url.searchParams.get('year') === '2020')).toBe(true)
    expect(router.currentRoute.value.query.year).toBe('2020')
    await router.push('/reports')
    await flushPromises()
    await router.push({ path: '/reports', query: { year: '2020', run_id: '42' } })
    await flushPromises()
    expect((app.get('input[name="year"]').element as HTMLInputElement).value).toBe('2020')
    expect(app.get('[data-report-run="42"] button[data-action="report-details"]').text()).toBe('收起成果')
    await app.get('form[aria-label="报告筛选"]').findAll('button').find((button) => button.text().includes('清除条件'))!.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({})
  } finally { app.unmount(); disposePinia(pinia) }
})


it('selects two published runs, persists the A/B comparison in the URL and aligns values by county code', async () => {
  const calls = stubComparisonReports()
  const pinia = createPinia()
  const router = createAppRouter(createMemoryHistory())
  const app = mount(App, { global: { plugins: [pinia, router] } })
  try {
    await router.push('/reports')
    await flushPromises()
    await app.get('[data-report-run="42"] button[data-action="compare-a"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.compare_a).toBe('42')
    await app.get('[data-report-run="43"] button[data-action="compare-b"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.compare_b).toBe('43')
    const comparison = app.get('[aria-label="运行对比"]')
    await vi.waitFor(() => expect(comparison.get('table').text()).toContain('0.5'))
    expect(comparison.text()).toContain('共同有效区县 2 / 3')
    expect(comparison.text()).toContain('500103')
    expect(calls.some((url) => url.pathname.endsWith('/42/rows') && url.searchParams.get('metric') === 'target_area_km2')).toBe(true)
    expect(calls.some((url) => url.pathname.endsWith('/43/rows') && url.searchParams.get('year') === '2020')).toBe(true)
    await router.push('/reports')
    await flushPromises()
    expect(router.currentRoute.value.query.compare_a).toBeUndefined()
    expect(router.currentRoute.value.query.compare_b).toBeUndefined()
    expect(app.find('[aria-label="运行对比"]').exists()).toBe(false)
  } finally { app.unmount(); disposePinia(pinia) }
})

it('keeps report figure selections local and refuses charts from another snapshot', async () => {
  let mismatch = true
  const calls = stubReports((url) => {
    const county = url.searchParams.get('region_code')
    return { ...charts, snapshot_id: mismatch ? 99 : charts.snapshot_id,
      series: county ? charts.series.filter((item) => item.region_code === county) : charts.series }
  })
  const pinia = createPinia()
  const selection = useSelectionStore(pinia)
  selection.applyRun({ ...run, run_id: 7, snapshot_id: 99 })
  const original = { ...selection.state }
  const router = createAppRouter(createMemoryHistory())
  const app = mount(App, { global: { plugins: [pinia, router] } })
  try {
    await router.push('/reports')
    await flushPromises()
    const row = app.get('[data-report-run="42"]')
    await row.get('[data-action="report-details"]').trigger('click')
    await flushPromises()
    await row.get('[data-action="report-charts"]').trigger('click')
    await flushPromises()
    await vi.dynamicImportSettled()
    await vi.waitFor(() => expect(row.get('[role="alert"]').text()).toContain('不匹配'))
    expect(row.find('table[aria-label="趋势表格视图"]').exists()).toBe(false)
    mismatch = false
    await row.get('[role="alert"] button').trigger('click')
    await flushPromises()
    const year = row.get<HTMLSelectElement>('select[name="figure-year"]')
    expect(year.find('option[value="2015"]').exists()).toBe(false)
    await row.get('select[name="figure-metric"]').setValue('target_area_km2')
    await year.setValue('2015')
    await row.get('select[name="figure-county"]').setValue('500102')
    await vi.waitFor(() => expect(row.get('table[aria-label="趋势表格视图"]').text()).toContain('0.0045 km²'))
    expect(calls.some((url) => url.pathname.endsWith('/charts') && url.searchParams.get('region_code') === '500102')).toBe(true)
    const map = new URL(row.get('[data-action="open-result-map"]').attributes('href')!, location.origin)
    expect(Object.fromEntries(map.searchParams)).toEqual({ snapshot_id: '11', run_id: '42', region_code: '500102', year: '2015', metric: 'target_area_km2' })
    expect(selection.state).toEqual(original)
    expect(router.currentRoute.value.query).toEqual({ run_id: '42' })
    await row.get('[data-action="report-details"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({})
    expect(row.find('table[aria-label="趋势表格视图"]').exists()).toBe(false)
  } finally { app.unmount(); disposePinia(pinia) }
})
