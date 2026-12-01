import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, disposePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { setCsrfToken } from '../api/http'
import { useCatalogHeadStore } from '../stores/catalogHead'
import Room from '../views/AnalysisRoom.vue'
const expansion = { kind: 'expansion', title: '建设用地扩张', method_version: 'expansion-v1', method_available: true, parameters: {} }
const product = { product: 'fixture-clcd', legend_digest: 'a'.repeat(64), years: [2015, 2020], built_class: 8 }

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
  setCsrfToken('')
})

async function openRoom(years: number[], respondToPost?: (request: Request) => Promise<Response>, options: {
  path?: string; snapshot?: number; detail?: object; availability?: object; templates?: object[]; charts?: object
  rows?: { region_code: string; year: number; value: number | null; metric: string; unit: string; start_year: number | null; evidence_key: string }[]
} = {}) {
  let detailReads = 0
  const fetchApi = vi.fn(async (request: Request) => {
    const url = new URL(request.url)
    switch (url.pathname) {
      case '/api/v1/analysis/templates': return Response.json({ results: options.templates ?? [expansion] })
      case '/api/v1/analysis/availability': return Response.json(options.availability ?? {
        snapshot_id: 4, boundary_editions: [{ id: 5, label: '合成区划', county_count: 2 }],
        raster_products: [{ ...product, years }], panel_years: [], runs: [],
        templates: [{ kind: 'expansion', available: years.length >= 2, reasons: years.length < 2 ? ['缺少两期兼容栅格'] : [] }],
      })
      case '/api/v1/library/versions': return Response.json({ count: 0, next: null, results: [] })
      case '/api/v1/analysis/group-sets': return Response.json({ count: 0, next: null, results: [] })
      case '/api/v1/analysis/schemes': return Response.json({ count: 0, results: [] })
      case '/api/v1/regions': return Response.json({ type: 'FeatureCollection', features: [], count: 0, next: null, province_options: [] })
      case '/api/v1/analysis/runs':
        if (request.method === 'POST' && respondToPost) return respondToPost(request)
        return Response.json({ count: 0, next: null, results: [] })
      case '/api/v1/analysis/runs/17': {
        if (options.detail) return Response.json(options.detail)
        detailReads++
        return Response.json({ ...expansion, run_id: 17, snapshot_id: 4, boundary_edition_id: 5,
          status: detailReads === 1 ? 'running' : 'failed', stage: detailReads === 1 ? 'compute' : 'publish',
          completed: 2, total: 4, error: detailReads === 1 ? null : { code: 'publish_failed', message: '发布失败' }, parameters: {},
          available_years: [], metrics: [], freshness: null, region_codes: [],
        })
      }
      case '/api/v1/analysis/runs/17/charts': return Response.json(options.charts ?? {
        run_id: 17, snapshot_id: 4, series: [], ranking: [], transitions: [], scatter: [], sensitivity: null, association: null, groups: [],
      })
      case '/api/v1/analysis/runs/17/rows': {
        const selected = url.searchParams.get('region_code')
        const rows = (options.rows ?? []).filter((row) => !selected || row.region_code === selected)
        return Response.json({ count: rows.length, next: null, results: rows })
      }
      default: throw new Error(`Unexpected request: ${request.method} ${url.pathname}`)
    }
  })
  vi.stubGlobal('fetch', fetchApi)
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/analysis', component: Room }, { path: '/map', component: { template: '<p>地图</p>' } },
  ] })
  await router.push(options.path ?? '/analysis')
  const pinia = createPinia()
  useCatalogHeadStore(pinia).head = { snapshot_id: options.snapshot ?? 4, revision: 1 }
  const page = mount(Room, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return { page, fetchApi, close: () => { page.unmount(); disposePinia(pinia) } }
}

it('shows the server reason for a missing expansion period and blocks submission', async () => {
  const { page, fetchApi, close } = await openRoom([2015])
  try {
    expect(page.text()).toContain('缺少两期兼容栅格')
    expect(page.get('button[type="submit"]').attributes('disabled')).toBeDefined()
    await page.get('form').trigger('submit')
    expect(fetchApi.mock.calls.filter(([request]) => request.method === 'POST')).toHaveLength(0)
  } finally { close() }
})

it('submits the selected two periods once and renders only the real worker stages', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  setCsrfToken('test-csrf')
  const posts: unknown[] = []
  const { page, close } = await openRoom([2015, 2020], async (request) => {
    expect(request.headers.get('X-CSRFToken')).toBe('test-csrf')
    posts.push(await request.json())
    return Response.json({ run_id: 17, job_id: 'fixture-job' }, { status: 202 })
  })
  try {
    await page.get('input[name="year"][value="2015"]').setValue(true)
    await page.get('input[name="year"][value="2020"]').setValue(true)
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(posts).toEqual([{
      kind: 'expansion', snapshot_id: 4, request_id: expect.stringMatching(/^[\da-f-]{36}$/i),
      parameters: { boundary_edition_id: 5, region_codes: [], years: [2015, 2020],
        product: product.product, legend_digest: product.legend_digest, minimum_coverage: 1 },
    }])
    expect(page.get('[data-stage="compute"]').attributes('data-state')).toBe('running')
    expect(page.get('[data-stage="publish"]').attributes('data-state')).toBe('pending')
    await vi.advanceTimersByTimeAsync(2500)
    expect(page.get('[data-stage="publish"]').attributes('data-state')).toBe('failed')
    expect(page.get('[aria-label="运行进度"] [role="alert"]').text()).toBe('发布失败')
  } finally { close() }
})

const intensive = { ...expansion, kind: 'intensive', title: '集约利用评价', method_version: 'topsis-v1' }
const areaSource = { kind: 'expansion', run_id: 18, title: '面积来源', years: [2015, 2020],
  boundary_edition_id: 5, region_codes: ['500101', '500102'] }
const dependencyAvailability = {
  snapshot_id: 4, panel_years: [2015, 2020, 2022], raster_products: [],
  boundary_editions: [{ id: 5, label: '合成区划', county_count: 2 }],
  templates: [{ kind: 'intensive', available: true, reasons: [] }], runs: [areaSource],
}

it('restricts intensive years to the selected same-snapshot area run', async () => {
  const posts: unknown[] = []
  const { page, close } = await openRoom([], async (request) => {
    posts.push(await request.json())
    return Response.json({ run_id: 17, job_id: 'fixture-job' }, { status: 202 })
  }, { templates: [expansion, intensive], availability: dependencyAvailability })
  try {
    await page.get('[data-template="intensive"]').trigger('click')
    await page.get('select[name="area_run_id"]').setValue('18')
    expect(page.find('input[name="year"][value="2022"]').exists()).toBe(false)
    await page.get('input[name="year"][value="2015"]').setValue(true)
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(posts).toEqual([expect.objectContaining({ kind: 'intensive', snapshot_id: 4,
      parameters: expect.objectContaining({ boundary_edition_id: 5, area_run_id: 18, years: [2015] }),
    })])
  } finally { close() }
})

it('keeps the historical run and blocks new-snapshot reprocessing without compatible replacements', async () => {
  const { page, close, fetchApi } = await openRoom([], undefined, {
    path: '/analysis?run_id=17&snapshot_id=3',
    availability: { ...dependencyAvailability, runs: [{ ...areaSource, years: [2020] }] },
    detail: { ...intensive, run_id: 17, snapshot_id: 3, boundary_edition_id: 5, status: 'succeeded',
      stage: 'publish', completed: 1, total: 1, available_years: [2015, 2020], region_codes: ['500101', '500102'], metrics: [],
      parameters: { years: [2015, 2020], area_run_id: 12 }, freshness: { status: 'recompute', reason: '相关输入已更新' },
    },
  })
  try {
    expect(page.text()).toContain('相关输入已更新')
    await page.get('[data-action="prepare-rerun"]').trigger('click')
    await flushPromises()
    expect(page.text()).toContain('没有兼容的面积来源')
    expect(page.get('[data-action="rerun-active"]').attributes('disabled')).toBeDefined()
    expect(fetchApi.mock.calls.filter(([request]) => request.method === 'POST')).toHaveLength(0)
    expect(page.text()).toContain('运行 #17 · 快照 #3')
  } finally { close() }
})

it('links a ranked county through the fixed run and leaves export disabled for an unrendered chart', async () => {
  const ranked = ['500101', '500102'].map((region_code, i) => ({ region_code, year: 2020, start_year: null,
    metric: 'topsis_rank', value: i + 1, unit: '名次', evidence_key: `rank-${i}` }))
  const scores = ranked.map((row, i) => ({ ...row, metric: 'topsis_score', value: 1 - i / 2, unit: 'ratio' }))
  const { page, close } = await openRoom([], undefined, {
    path: '/analysis?run_id=17&snapshot_id=4',
    detail: { ...intensive, run_id: 17, snapshot_id: 4, boundary_edition_id: 5, status: 'succeeded',
      stage: 'publish', error: null, completed: 1, total: 1, available_years: [2020], region_codes: ranked.map((row) => row.region_code),
      metrics: [{ key: 'topsis_rank', label: '集约利用名次', years: [2020], unit: '名次', min: 1, max: 2 },
        { key: 'topsis_score', label: '集约利用得分', years: [2020], unit: 'ratio', min: 0, max: 1 }],
      parameters: {}, freshness: null, artifacts: { csv: 'registered', geojson: 'registered', report: 'registered' },
    },
    charts: { run_id: 17, snapshot_id: 4, series: [...ranked, ...scores], ranking: ranked, transitions: [],
      scatter: [], sensitivity: null, association: null, groups: [] },
    rows: [...ranked, ...scores],
  })
  try {
    const chart = page.get('[data-chart="ranking"]')
    expect(chart.get('[data-action="chart-png"]').attributes('disabled')).toBeDefined()
    await chart.get('[data-chart-region="500102"]').trigger('click')
    await flushPromises()
    const map = new URL(page.get('[data-action="open-result-map"]').attributes('href') ?? '', location.origin)
    expect(Object.fromEntries(map.searchParams)).toEqual({ run_id: '17', snapshot_id: '4', year: '2020', metric: 'topsis_score', region_code: '500102' })
    const csv = new URL(page.get('[data-export="csv"]').attributes('href') ?? '', location.origin)
    expect(csv.origin).toBe(location.origin)
    expect(csv.pathname).toBe('/api/v1/analysis/runs/17/export/csv')
  } finally { close() }
})
