import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, disposePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../App.vue'
import { endSession } from '../api/http'
import { useSelectionStore } from '../stores/selection'
import { useToastStore } from '../stores/toasts'

const storageKey = 'land-observatory-theme-v1'
const themes = ['mountain-mist', 'forest', 'sakura', 'midnight', 'nebula', 'cyber']
const view = { template: '<h1>研究视图</h1>' }

async function openWorkspace(health?: (request: Request) => Response | Promise<Response>) {
  const fetchApi = vi.fn(async (request: Request) => {
    const { pathname } = new URL(request.url)
    if (pathname === '/api/v1/auth/session') return Response.json({ authenticated: true, username: '研究员', csrf_token: 'fixture' })
    if (pathname === '/api/v1/library/current') return Response.json({ snapshot_id: 7, revision: 2 })
    if (pathname === '/api/v1/health' && health) return health(request)
    throw new Error(`Unexpected request: ${pathname}`)
  })
  vi.stubGlobal('fetch', fetchApi)
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/', name: 'home', component: view }, { path: '/data', name: 'data', component: view },
    { path: '/map', name: 'map', component: view }, { path: '/analysis', name: 'analysis', component: view },
    { path: '/assistant', name: 'assistant', component: view }, { path: '/reports', name: 'reports', component: view },
    { path: '/login', name: 'login', component: view, meta: { public: true } },
  ] })
  const pinia = createPinia()
  const { useSessionStore } = await import('../stores/session')
  await useSessionStore(pinia).ensureSession()
  await router.push('/')
  const app = mount(App, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return { app, pinia, router, close: () => { app.unmount(); disposePinia(pinia) } }
}

afterEach(() => {
  window.localStorage.removeItem(storageKey)
  document.documentElement.removeAttribute('data-theme')
  document.documentElement.classList.remove('dark')
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('applies all six themes, including Element Plus dark mode only on dark presets', async () => {
  const { app, close } = await openWorkspace()
  try {
    const select = app.get('select[aria-label="工作区主题"]')
    expect(select.findAll('option').map((item) => item.attributes('value'))).toEqual(themes)
    for (const [index, theme] of themes.entries()) {
      await select.setValue(theme)
      expect(document.documentElement.dataset.theme).toBe(theme)
      expect(document.documentElement.classList.contains('dark')).toBe(index >= 3)
      expect(window.localStorage.getItem(storageKey)).toBe(theme)
    }
  } finally { close() }
})

it('restores the saved theme and rejects an unknown stored preset', async () => {
  window.localStorage.setItem(storageKey, 'nebula')
  const saved = await openWorkspace()
  try {
    expect((saved.app.get('select[aria-label="工作区主题"]').element as HTMLSelectElement).value).toBe('nebula')
    expect(document.documentElement.dataset.theme).toBe('nebula')
  } finally { saved.close() }
  window.localStorage.setItem(storageKey, 'not-a-theme')
  const fallback = await openWorkspace()
  try { expect(document.documentElement.dataset.theme).toBe('cyber') }
  finally { fallback.close() }
})

it('can switch themes when browser storage is blocked', async () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('Storage unavailable') })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('Storage unavailable') })
  const { app, close } = await openWorkspace()
  try {
    expect(document.documentElement.dataset.theme).toBe('cyber')
    await app.get('select[aria-label="工作区主题"]').setValue('forest')
    expect(document.documentElement.dataset.theme).toBe('forest')
  } finally { close() }
})

it('keeps a single primary nav, reports entry, current location, and real snapshot context', async () => {
  const { app, router, close } = await openWorkspace()
  try {
    const nav = app.get('nav[aria-label="工作区"]')
    expect(nav.get('a[aria-current="page"]').attributes('href')).toBe('/')
    expect(nav.get('a[href="/reports"]').text()).toContain('报告中心')
    expect(app.get('a[href="#workspace-content"]').text()).toContain('跳到正文')
    expect(app.get('main#workspace-content').text()).toContain('研究视图')
    expect(app.text()).toContain('快照 #7')
    expect(app.get('a[aria-label="打开 AI 研究助手"]').attributes('href')).toBe('/assistant')
    await router.push('/reports')
    expect(nav.get('a[aria-current="page"]').attributes('href')).toBe('/reports')
  } finally { close() }
})


it('keeps the selected historical run context in the global toolbar and never shows a stale run for a new link', async () => {
  const { app, pinia, router, close } = await openWorkspace()
  try {
    const selection = useSelectionStore(pinia)
    selection.state = { snapshotId: 4, runId: 17, regionCode: '500101', year: 2023, metric: 'topsis_score' }
    await flushPromises()
    const context = app.get('[aria-label="当前研究上下文"]')
    expect(context.text()).toContain('快照 #4')
    expect(context.text()).toContain('运行 #17')
    expect(context.text()).toContain('区县 500101')
    expect(context.text()).toContain('年份 2023')
    expect(context.text()).toContain('指标 topsis_score')
    expect(context.text()).not.toContain('快照 #7')

    await router.push('/map?run_id=99&snapshot_id=8')
    await flushPromises()
    expect(app.get('[aria-label="当前研究上下文"]').text()).toContain('正在校验研究链接')
    expect(app.get('[aria-label="当前研究上下文"]').text()).not.toContain('运行 #17')
  } finally { close() }
})

it('checks protected service status only on demand and does not call an offline service', async () => {
  const online = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  const trace = 'a'.repeat(32)
  let resolve!: (value: Response) => void
  const health = vi.fn((request: Request) => {
    expect(request.method).toBe('GET')
    expect(request.cache).toBe('no-store')
    return new Promise<Response>((done) => { resolve = done })
  })
  const { app, close } = await openWorkspace(health)
  const methods = HTMLDialogElement.prototype
  const previous = Object.getOwnPropertyDescriptors(methods)
  Object.defineProperties(methods, {
    showModal: { configurable: true, value(this: HTMLDialogElement) { this.open = true } },
    close: { configurable: true, value(this: HTMLDialogElement) { this.open = false } },
  })
  try {
    expect(health).not.toHaveBeenCalled()
    await app.get('button[data-action="service-status"]').trigger('click')
    const dialog = app.get('dialog[open]')
    expect(dialog.text()).toContain('当前离线')
    expect(health).not.toHaveBeenCalled()
    online.mockReturnValue(true)
    window.dispatchEvent(new Event('online'))
    await flushPromises()
    expect(dialog.get('[role="status"]').text()).toContain('正在检查')
    expect(health).toHaveBeenCalledOnce()
    resolve(Response.json({ ready: false, database_available: true, library_storage: 'missing', trace_id: trace,
      catalog: { snapshot_id: 7, revision: 2, empty: true }, worker: { state: 'stale', last_seen_at: '2026-12-12T06:10:00Z' }, local_model_available: false }))
    await flushPromises()
    expect(dialog.text()).toContain('尚无资料')
    expect(dialog.text()).toContain('心跳过期')
    expect(dialog.text()).toContain(trace)
    await dialog.get('button[data-action="service-refresh"]').trigger('click')
    await flushPromises()
    resolve(Response.json({ code: 'health_unavailable', message: '暂时无法检查服务。' }, { status: 503 }))
    await flushPromises()
    expect(dialog.get('[role="alert"]').text()).toContain('检查失败')
    expect(dialog.text()).not.toContain(trace)
  } finally {
    close()
    for (const key of ['showModal', 'close']) {
      if (previous[key]) Object.defineProperty(methods, key, previous[key])
      else Reflect.deleteProperty(methods, key)
    }
  }
})

it('announces a dismissible workspace notification and clears it on session end', async () => {
  const { app, pinia, close } = await openWorkspace()
  const toasts = useToastStore(pinia)
  try {
    toasts.notify('原件已归档', 'success')
    await flushPromises()
    expect(app.get('[data-workspace-notice] [role="status"]').text()).toBe('原件已归档')
    await app.get('button[aria-label="关闭通知"]').trigger('click')
    expect(toasts.notice).toBeNull()
    toasts.notify('测试通知', 'warning')
    endSession()
    expect(toasts.notice).toBeNull()
  } finally { close() }
})


function stubNativeDialogs() {
  const prototype = HTMLDialogElement.prototype
  const previousShow = Object.getOwnPropertyDescriptor(prototype, 'showModal')
  const previousClose = Object.getOwnPropertyDescriptor(prototype, 'close')
  Object.defineProperties(prototype, {
    showModal: { configurable: true, value(this: HTMLDialogElement) { this.setAttribute('open', '') } },
    close: { configurable: true, value(this: HTMLDialogElement) {
      this.removeAttribute('open')
      this.dispatchEvent(new Event('close'))
    } },
  })
  return () => {
    if (previousShow) Object.defineProperty(prototype, 'showModal', previousShow)
    else Reflect.deleteProperty(prototype, 'showModal')
    if (previousClose) Object.defineProperty(prototype, 'close', previousClose)
    else Reflect.deleteProperty(prototype, 'close')
  }
}

it('uses the neon-cyan research theme on a clean first visit', async () => {
  const { app, close } = await openWorkspace()
  try {
    expect((app.get('select[aria-label="工作区主题"]').element as HTMLSelectElement).value).toBe('cyber')
    expect(document.documentElement.dataset.theme).toBe('cyber')
    expect(document.documentElement.classList.contains('dark')).toBe(true)
  } finally { close() }
})

it('opens the command palette, filters destinations and navigates with Enter', async () => {
  const restoreDialogs = stubNativeDialogs()
  const { app, router, close } = await openWorkspace()
  try {
    await app.get('button[data-action="command-palette"]').trigger('click')
    await flushPromises()
    const dialog = app.get('dialog.command-dialog')
    expect(dialog.attributes('open')).toBeDefined()
    const input = dialog.get('input[data-command-search]')
    await input.setValue('三维')
    const options = dialog.findAll('[role="option"]')
    expect(options).toHaveLength(1)
    expect(options[0].text()).toContain('空间探索')
    await input.trigger('keydown', { key: 'Enter' })
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/map')
    expect(app.get('dialog.command-dialog').attributes('open')).toBeUndefined()
  } finally {
    close()
    restoreDialogs()
  }
})

it('supports Ctrl+K and Alt+1–6 shortcuts without hijacking text inputs', async () => {
  const restoreDialogs = stubNativeDialogs()
  const { app, router, close } = await openWorkspace()
  try {
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true }))
    await flushPromises()
    expect(app.get('dialog.command-dialog').attributes('open')).toBeDefined()

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', metaKey: true, bubbles: true }))
    await flushPromises()
    expect(app.get('dialog.command-dialog').attributes('open')).toBeUndefined()

    const input = document.createElement('input')
    document.body.append(input)
    input.dispatchEvent(new KeyboardEvent('keydown', { key: '2', altKey: true, bubbles: true }))
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/')

    window.dispatchEvent(new KeyboardEvent('keydown', { key: '2', altKey: true, bubbles: true }))
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/map')
    input.remove()
  } finally {
    close()
    restoreDialogs()
  }
})
