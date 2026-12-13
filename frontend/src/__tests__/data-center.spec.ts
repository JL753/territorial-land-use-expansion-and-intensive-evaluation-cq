import { createPinia, disposePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { flushPromises, mount } from '@vue/test-utils'
import { libraryApi } from '../api/library'
import { useCatalogHeadStore } from '../stores/catalogHead'
import DataCenter from '../views/DataCenter.vue'

const upload = '00000000-0000-4000-8000-000000000001'
const batchRecord = {
  batch_id: 17, job_id: null, status: 'succeeded' as const, upload_ids: [upload],
  summary: { outcome: 'published' }, issues: {}, created_at: '2020-01-01T00:00:00Z',
  result_snapshot_id: 2, can_reopen: true, can_retry: false,
}

it('资料页可恢复已完成批次，并在目录中查对应的固定快照', async () => {
  const pinia = createPinia()
  const head = useCatalogHeadStore(pinia)
  head.head = { snapshot_id: 3, revision: 4 }
  const history = vi.spyOn(libraryApi, 'imports').mockResolvedValue({ count: 1, next: null, results: [batchRecord] })
  const detail = vi.spyOn(libraryApi, 'batch').mockResolvedValue(batchRecord)
  const fetchApi = vi.fn(async (request: Request) => {
    const url = new URL(request.url)
    if (url.pathname === '/api/v1/library/current') return Response.json(head.head)
    if (url.pathname === '/api/v1/library/catalog') {
      return Response.json({ count: 0, next: null, results: [], coverage: {}, snapshot_id: Number(url.searchParams.get('snapshot_id')) })
    }
    throw new Error('Unexpected request: ' + url.pathname)
  })
  vi.stubGlobal('fetch', fetchApi)
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/data', component: DataCenter, props: (route) => ({ initialSection: typeof route.query.section === 'string' ? route.query.section : undefined }) }] })
  await router.push('/data')
  await router.isReady()
  const view = mount(DataCenter, { attachTo: document.body, global: { plugins: [pinia, router] } })
  async function click(text: string) {
    const button = view.findAll('button').find((item) => item.text().trim() === text || item.text().includes(text))
    expect(button, text).toBeDefined()
    await button!.trigger('click')
    await flushPromises()
  }
  try {
    await flushPromises()
    expect(view.get('h1').text()).toBe('数据中心')
    const steps = view.get('ol[aria-label="资料入库流程"]')
    expect(steps.findAll('li strong').map((step) => step.text())).toEqual(['上传原件', '声明口径', '预览质检', '冲突核对', '发布快照'])
    expect(steps.find('[aria-current="step"]').exists()).toBe(false)
    expect(history).toHaveBeenCalledWith(1, expect.any(AbortSignal))
    await click('查看批次 #17')
    expect(detail).toHaveBeenCalledWith(17, expect.any(AbortSignal))
    expect(view.text()).toContain('结果快照 #2')
    await click('查看快照 #2')
    expect(view.get('#library-catalog-title').text()).toBe('标准资料与原件')
    expect(router.currentRoute.value.query).toMatchObject({ section: 'catalog', snapshot_id: '2' })
    const fetches = fetchApi.mock.calls.map(([req]) => new URL(req.url))
    expect(fetches.some((url) => url.pathname === '/api/v1/library/catalog' && url.searchParams.get('kind') === 'panel' && url.searchParams.get('snapshot_id') === '2')).toBe(true)
    expect(head.head?.snapshot_id).toBe(3)
    await click('回到当前快照')
    expect(router.currentRoute.value.query.snapshot_id).toBeUndefined()
    await click('数据源')
    expect(view.get('#source-directory-title').text()).toBe('数据源检索目录')
    expect(router.currentRoute.value.query.section).toBe('sources')
    expect(view.findAll('a[target="_blank"]').length).toBe(5)
    expect(fetches.every((url) => !url.pathname.startsWith('/api/v1/ingest/'))).toBe(true)
  } finally {
    view.unmount()
    disposePinia(pinia)
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  }
})


it('初始空快照显示真实入库引导，并将键盘焦点送到文件选择器', async () => {
  const pinia = createPinia()
  const head = useCatalogHeadStore(pinia)
  head.head = { snapshot_id: 1, revision: 0 }
  vi.spyOn(libraryApi, 'imports').mockResolvedValue({ count: 0, next: null, results: [] })
  const fetchApi = vi.fn(async (request: Request) => {
    const url = new URL(request.url)
    if (url.pathname === '/api/v1/library/current') return Response.json(head.head)
    if (url.pathname === '/api/v1/library/catalog') return Response.json({ count: 0, next: null, results: [], coverage: {}, snapshot_id: 1 })
    throw new Error('Unexpected request: ' + url.pathname)
  })
  vi.stubGlobal('fetch', fetchApi)
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/data', component: DataCenter }] })
  await router.push('/data')
  await router.isReady()
  const view = mount(DataCenter, { attachTo: document.body, global: { plugins: [pinia, router] } })
  try {
    await flushPromises()
    expect(view.get('#first-run-title').text()).toBe('先建立第一套可复算资料')
    expect(view.get('a[download]').attributes('href')).toBe('/templates/county-panel-template.csv')
    await view.get('.first-run-primary').trigger('click')
    expect(document.activeElement).toBe(view.get('#library-files').element)
  } finally {
    view.unmount()
    disposePinia(pinia)
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  }
})
