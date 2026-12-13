import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, disposePinia } from 'pinia'
import { useCatalogHeadStore } from '../stores/catalogHead'
import { createMemoryHistory, createRouter } from 'vue-router'
import Home from '../views/Home.vue'

function openOverview(respond: (url: URL) => Response | Promise<Response>) {
  const fetchApi = vi.fn((request: Request) => respond(new URL(request.url)))
  vi.stubGlobal('fetch', fetchApi)
  const pinia = createPinia()
  const head = useCatalogHeadStore(pinia)
  head.head = { snapshot_id: 11, revision: 4 }
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: Home }, { path: '/data', component: { template: '<div />' } }] })
  const view = mount(Home, { global: { plugins: [pinia, router], stubs: { GeoScene: true } } })
  return { view, head, router, urls: () => fetchApi.mock.calls.map(([request]) => new URL(request.url)), close() {
    view.unmount()
    disposePinia(pinia)
    vi.unstubAllGlobals()
  } }
}

it('首页以活动快照的完整统计口径展示面板覆盖、已发布成果与待核对组', async () => {
  const overview = openOverview((url) => {
    if (url.pathname.endsWith('/catalog')) return Response.json({ snapshot_id: 11, count: 48, coverage: { regions: 6, years: [2015, 2020] }, results: [], next: 2 })
    if (url.pathname.endsWith('/runs')) return Response.json({ count: 23, results: [], next: 2 })
    if (url.pathname.endsWith('/conflicts')) return Response.json({ count: 2, snapshot_id: 11, revision: 4, results: [], next: null })
    throw new Error(`Unexpected request: ${url.pathname}`)
  })
  try {
    await flushPromises()
    expect(overview.view.get('h1').text()).toBe('研究总览')
    expect(overview.view.get('[data-overview="coverage"] dd').text()).toBe('6 县')
    expect(overview.view.get('[data-overview="coverage"]').text()).toContain('2015、2020')
    expect(overview.view.get('[data-overview="reports"] dd').text()).toBe('23 项')
    expect(overview.view.get('[data-overview="conflicts"] dd').text()).toBe('2 组')
    expect(overview.view.get('[data-workflow="archive"]').attributes('data-state')).toBe('ready')
    expect(overview.view.get('[data-workflow="quality"]').attributes('data-state')).toBe('warning')
    expect(overview.view.get('[data-workflow="analysis"]').attributes('data-state')).toBe('ready')
    expect(overview.view.get('[data-workflow="report"]').attributes('data-state')).toBe('ready')
    expect(overview.urls().find((url) => url.pathname.endsWith('/catalog'))?.searchParams.get('snapshot_id')).toBe('11')
    const reports = overview.urls().find((url) => url.pathname.endsWith('/runs'))?.searchParams
    expect(reports?.get('status')).toBe('succeeded')
    expect(reports?.get('snapshot_id')).toBe('11')
  } finally { overview.close() }
})

it('区分缺件、真实空结果、服务失败与其他修订的冲突计数', async () => {
  const overview = openOverview((url) => {
    if (url.pathname.endsWith('/catalog')) return Response.json({ snapshot_id: 11, coverage: { regions: 0, years: [] }, count: 0, results: [], next: null })
    if (url.pathname.endsWith('/runs')) return new Response(null, { status: 503 })
    if (url.pathname.endsWith('/conflicts')) return Response.json({ count: 99, snapshot_id: 11, revision: 5, results: [], next: null })
    throw new Error(`Unexpected request: ${url.pathname}`)
  })
  try {
    await flushPromises()
    expect(overview.view.get('[data-overview="coverage"] dd').text()).toBe('缺件')
    expect(overview.view.get('[data-overview="reports"] dd').text()).toBe('读取失败')
    expect(overview.view.get('[data-overview="conflicts"] dd').text()).toBe('修订已变化')
    expect(overview.view.text()).not.toContain('99 组')
    expect(overview.view.get('[data-workflow="quality"]').attributes('data-state')).toBe('unknown')
    expect(overview.view.get('[data-workflow="analysis"]').attributes('data-state')).toBe('error')
    expect(overview.view.get('[data-workflow="report"]').attributes('data-state')).toBe('error')
  } finally { overview.close() }
})

it('切换快照时清空旧统计，忽略迟到的旧响应', async () => {
  let reply: (response: Response) => void = () => { throw new Error('missing request') }
  const delayed = new Promise<Response>((resolve) => { reply = resolve })
  const overview = openOverview((url) => {
    const snapshot = Number(url.searchParams.get('snapshot_id'))
    if (url.pathname.endsWith('/catalog')) return snapshot === 11 ? delayed : Response.json({ snapshot_id: 12, coverage: { regions: 3, years: [2022] } })
    if (url.pathname.endsWith('/runs')) return Response.json({ count: 0, results: [], next: null })
    if (url.pathname.endsWith('/conflicts')) return Response.json({ count: 0, snapshot_id: 12, revision: 5, results: [], next: null })
    throw new Error(`Unexpected request: ${url.pathname}`)
  })
  try {
    await flushPromises()
    expect(overview.view.get('[data-overview="coverage"] dd').text()).toBe('读取中…')
    overview.head.head = { snapshot_id: 12, revision: 5 }
    await flushPromises()
    reply(Response.json({ snapshot_id: 11, coverage: { regions: 900 } }))
    await flushPromises()
    expect(overview.view.get('[data-overview="coverage"] dd').text()).toBe('3 县')
    expect(overview.view.get('[data-overview="reports"] dd').text()).toBe('暂无成果')
    expect(overview.view.get('[data-overview="conflicts"] dd').text()).toBe('无待核对')
    expect(overview.view.get('[data-workflow="archive"]').attributes('data-state')).toBe('ready')
    expect(overview.view.get('[data-workflow="quality"]').attributes('data-state')).toBe('ready')
    expect(overview.view.get('[data-workflow="analysis"]').attributes('data-state')).toBe('pending')
    expect(overview.view.get('[data-workflow="report"]').attributes('data-state')).toBe('pending')
  } finally { overview.close() }
})


it('初始空快照在总览展示首次入库引导，资料归档状态不会误报就绪', async () => {
  const overview = openOverview((url) => {
    if (url.pathname.endsWith('/catalog')) return Response.json({ snapshot_id: 11, count: 0, coverage: { regions: 0, years: [] }, results: [], next: null })
    if (url.pathname.endsWith('/runs')) return Response.json({ count: 0, results: [], next: null })
    if (url.pathname.endsWith('/conflicts')) return Response.json({ count: 0, snapshot_id: 11, revision: 0, results: [], next: null })
    throw new Error(`Unexpected request: ${url.pathname}`)
  })
  try {
    overview.head.head = { snapshot_id: 11, revision: 0 }
    await flushPromises()
    expect(overview.view.get('[data-workflow="archive"]').attributes('data-state')).toBe('pending')
    expect(overview.view.get('[data-workflow="archive"]').text()).toContain('初始空快照')
    expect(overview.view.get('#first-run-title').text()).toBe('先建立第一套可复算资料')
    await overview.view.get('.first-run-primary').trigger('click')
    await flushPromises()
    expect(overview.router.currentRoute.value.path).toBe('/data')
  } finally { overview.close() }
})
