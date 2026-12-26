import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, disposePinia, type Pinia } from 'pinia'
import { createMemoryHistory } from 'vue-router'
import App from '../App.vue'
import { requestJson } from '../api/http'
import { createAppRouter } from '../router'
import { useCatalogHeadStore } from '../stores/catalogHead'

let wrapper: VueWrapper | undefined
let pinia: Pinia | undefined

afterEach(() => {
  wrapper?.unmount()
  if (pinia) disposePinia(pinia)
  vi.unstubAllGlobals()
})

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), {
  status, headers: { 'Content-Type': 'application/json' },
})

function setupSession() {
  const router = createAppRouter(createMemoryHistory())
  // These tests cover the production shell and guards, not the data fetching inside each page.
  for (const record of router.getRoutes()) {
    if (record.meta.public || !record.name) continue
    router.removeRoute(record.name)
    router.addRoute({ name: record.name, path: record.path, meta: record.meta, component: { template: '<div />' } })
  }
  let authenticated = false
  const fetchApi = vi.fn(async (request: Request) => {
    const path = new URL(request.url).pathname
    expect(request.credentials).toBe('same-origin')
    if (path === '/api/v1/auth/session') {
      return json({ authenticated, username: authenticated ? '研究员' : null, csrf_token: 'before-login' })
    }
    if (path === '/api/v1/auth/login') {
      expect(request.headers.get('X-CSRFToken')).toBe('before-login')
      const body: { username: string; password: string } = await request.json()
      if (body.password !== 'fixture-password') {
        return json({ code: 'invalid_credentials', message: '用户名或密码错误。', fields: {} }, 401)
      }
      expect(body.username).toBe('研究员')
      authenticated = true
      return json({ authenticated, username: body.username, csrf_token: 'after-login' })
    }
    if (path === '/api/v1/auth/logout') {
      expect(request.headers.get('X-CSRFToken')).toBe('after-login')
      authenticated = false
      return new Response(null, { status: 204 })
    }
    if (path === '/api/v1/library/current') {
      return authenticated ? json({ snapshot_id: 7, revision: 2 })
        : json({ code: 'not_authenticated', message: '请先登录。', fields: {} }, 401)
    }
    throw new Error(`Unexpected request: ${request.method} ${path}`)
  })
  vi.stubGlobal('fetch', fetchApi)
  pinia = createPinia()
  wrapper = mount(App, { global: { plugins: [pinia, router] } })
  return { fetchApi, app: wrapper, pinia, router, expire: () => { authenticated = false } }
}

async function submitLogin(app: VueWrapper, password: string) {
  await app.get('input[autocomplete="username"]').setValue('研究员')
  await app.get('input[type="password"]').setValue(password)
  await app.get('form').trigger('submit')
  await flushPromises()
}

describe('会话和导航', () => {
  it('将匿名地图深链接拦截到登录页，未登录时不渲染工作区', async () => {
    const { app, fetchApi, router } = setupSession()
    await router.push('/map?year=2020#evidence')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query.next).toBe('/map?year=2020#evidence')
    expect(app.find('nav').exists()).toBe(false)
    expect(fetchApi).toHaveBeenCalledTimes(1)
  })

  it('保留凭据错误，登录成功后回到原地址并用轮换令牌退出', async () => {
    const { app, pinia: state, router } = setupSession()
    await router.push('/map?year=2022')
    await submitLogin(app, 'wrong-password')
    expect(router.currentRoute.value.path).toBe('/login')
    expect(app.get('[role="alert"]').text()).toContain('用户名或密码错误')
    expect(JSON.stringify(state.state.value)).not.toContain('wrong-password')
    await submitLogin(app, 'fixture-password')
    expect(router.currentRoute.value.fullPath).toBe('/map?year=2022')
    expect(app.text()).toContain('快照 #7')
    expect(JSON.stringify(state.state.value)).not.toContain('fixture-password')
    expect(app.get('nav[aria-label="工作区"]').findAll('a').map((link) => link.attributes('href'))).toEqual([
      '/?source=live', '/map?year=2022', '/analysis', '/data', '/reports', '/assistant',
      '/?source=archive&page=31&style=night', '/?source=archive&page=34&style=night',
    ])
    await app.get('button[aria-label="退出登录"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/login')
    expect(app.find('nav').exists()).toBe(false)
    await router.push('/analysis')
    expect(router.currentRoute.value.query.next).toBe('/analysis')
    await expect(requestJson('/library/current')).rejects.toMatchObject({ status: 401 })
  })

  it('登录后不跟随站外或非业务路由的 next', async () => {
    const { app, router } = setupSession()
    await router.push({ path: '/login', query: { next: '/\\external.invalid/path' } })
    await submitLogin(app, 'fixture-password')
    expect(router.currentRoute.value.path).toBe('/')
  })

  it('业务请求会话失效后清空快照并拦截已打开的工作区', async () => {
    const { app, router, pinia: state, expire } = setupSession()
    await router.push('/map?year=2020')
    await submitLogin(app, 'fixture-password')
    expire()
    await expect(requestJson('/library/current')).rejects.toMatchObject({ status: 401 })
    await flushPromises()
    expect(router.currentRoute.value.query.next).toBe('/map?year=2020')
    expect(useCatalogHeadStore(state).head).toBeNull()
    expect(app.find('nav').exists()).toBe(false)
  })
})
