import { createHash } from 'node:crypto'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { loginAt } from './fixtures'

const appRoutes = ['/', '/map', '/analysis', '/assistant', '/data', '/reports', '/login']
const sessionPath = '/api/v1/auth/session'
const healthPath = '/api/v1/health'
const resultsPath = '/api/v1/analysis/runs'
const reportPath = `${resultsPath}/1/export/report`
const marker = 'fixture-only,not-for-offline\n'

async function archiveOriginal(request: APIRequestContext): Promise<string> {
  const bytes = Buffer.from(marker)
  const digest = createHash('sha256').update(bytes).digest('hex')
  const session = await request.get(sessionPath)
  expect(await session.json()).toMatchObject({ authenticated: true, csrf_token: expect.any(String) })
  const { csrf_token: csrf } = await session.json() as { csrf_token: string }
  const headers = { 'X-CSRFToken': csrf }
  const created = await request.post('/api/v1/library/uploads', {
    headers, data: { filename: 'offline-fixture.csv', byte_size: bytes.length },
  })
  expect(created.status()).toBe(200)
  const { upload_id: uploadId } = await created.json() as { upload_id: string }
  const upload = `/api/v1/library/uploads/${uploadId}`
  const part = await request.put(`${upload}/parts/0`, {
    headers: { ...headers, 'X-Chunk-SHA256': digest, 'Content-Type': 'application/octet-stream' }, data: bytes,
  })
  expect(part.status()).toBe(204)
  const complete = await request.post(`${upload}/complete`, { headers })
  expect(complete.status()).toBe(200)
  expect(await complete.json()).toMatchObject({ asset_sha256: digest })
  return `/api/v1/library/assets/${digest}/download`
}

async function waitForWorker(page: Page) {
  await expect.poll(() => page.evaluate(() => navigator.serviceWorker?.controller?.scriptURL ?? ''), {
    timeout: 20_000,
  }).toMatch(/\/land-shell-worker\.js$/)
}

async function browserRead(page: Page, path: string) {
  // Unlike APIRequestContext, this fetch is from a real controlled page.
  return page.evaluate(async (url) => {
    try {
      const response = await fetch(url)
      return { status: response.status, cacheControl: response.headers.get('Cache-Control'), body: await response.text() }
    } catch {
      return null
    }
  }, path)
}

test('Django serves only exact shell routes and the first screen uses local resources', async ({ context, page, request }) => {
  const index = await request.get('/')
  expect(index.status()).toBe(200)
  const html = await index.text()
  expect(html).toContain('id="app"')
  for (const path of appRoutes) {
    const response = await request.get(path)
    expect(response.status(), path).toBe(200)
    expect(response.headers()['content-type'], path).toContain('text/html')
    expect(await response.text(), path).toBe(html)
  }
  for (const path of ['/analysis/', '/data/unknown', '/media/private.csv', '/shell-assets.json']) {
    expect((await request.get(path)).status(), path).toBe(404)
  }
  const template = await request.get('/templates/county-panel-template.csv')
  expect(template.status()).toBe(200)
  expect(template.headers()['content-type']).toContain('text/csv')
  expect(await template.text()).toContain('行政区划代码,区县名称,年份')
  const admin = await request.get('/admin/', { maxRedirects: 0 })
  expect(admin.status()).toBe(302)
  expect(admin.headers().location).toContain('/admin/login/')
  expect((await request.get(reportPath)).status()).toBe(401)

  const outside = new Set<string>()
  const origin = new URL(index.url()).origin
  await context.route((url) => ['http:', 'https:'].includes(url.protocol) && url.origin !== origin, async (route) => {
    outside.add(new URL(route.request().url()).origin)
    await route.abort()
  })
  context.on('request', (resource) => {
    const url = new URL(resource.url())
    if (['http:', 'https:'].includes(url.protocol) && url.origin !== origin) outside.add(url.origin)
  })
  await page.goto('/analysis')
  await expect(page).toHaveURL(/\/login\?next=/)
  await expect(page.getByRole('heading', { name: '登录研究工作区' })).toBeVisible()
  await waitForWorker(page)
  expect(await browserRead(page, '/cesium/Workers/createGeometry.js')).toMatchObject({
    status: 200, body: expect.stringContaining('export'),
  })
  expect(await browserRead(page, sessionPath)).toMatchObject({ status: 200, cacheControl: expect.stringContaining('no-store') })
  expect([...outside]).toEqual([])
})

test('after real logout the offline shell restores neither authentication nor private responses', async ({ context, page }) => {
  await loginAt(page, '/data')
  await waitForWorker(page)
  expect(await browserRead(page, '/templates/county-panel-template.csv')).toMatchObject({ status: 200, body: expect.stringContaining('行政区划代码,区县名称,年份') })
  const downloadPath = await archiveOriginal(page.request)
  expect(await browserRead(page, downloadPath)).toMatchObject({ status: 200, body: marker })
  expect(await browserRead(page, resultsPath)).toMatchObject({ status: 200, cacheControl: expect.stringContaining('no-store') })
  expect(await browserRead(page, healthPath)).toMatchObject({ status: 200, cacheControl: expect.stringContaining('no-store') })
  expect(await browserRead(page, sessionPath)).toMatchObject({ status: 200, body: expect.stringContaining('"authenticated": true') })

  const logout = page.waitForResponse((response) => new URL(response.url()).pathname === '/api/v1/auth/logout'
    && response.request().method() === 'POST')
  await page.getByRole('button', { name: '退出登录', exact: true }).click()
  expect((await logout).status()).toBe(204)
  await expect(page).toHaveURL(/\/login$/)
  expect(await (await page.request.get(sessionPath)).json()).toMatchObject({ authenticated: false, username: null })
  expect((await page.request.get(downloadPath)).status()).toBe(401)
  expect((await page.request.get(resultsPath)).status()).toBe(401)

  const cached = await page.evaluate(async () => (await Promise.all((await caches.keys()).map(async (name) => {
    const cache = await caches.open(name)
    return (await cache.keys()).map((request) => ({ url: request.url, credentials: request.credentials }))
  }))).flat())
  const origin = new URL(page.url()).origin
  expect(cached.map(({ url }) => new URL(url).pathname)).toContain('/')
  expect(cached.some(({ url }) => new URL(url).pathname.startsWith('/assets/'))).toBe(true)
  for (const entry of cached) {
    const url = new URL(entry.url)
    expect(url.origin).toBe(origin)
    expect(url.search).toBe('')
    expect(url.pathname).toMatch(/^\/(?:$|favicon\.svg$|manifest\.webmanifest$|assets\/[\w.-]+-[\w-]{8,}\.[a-z0-9]+$|templates\/county-panel-template\.csv$)/)
    expect(entry.credentials).toBe('omit')
  }

  await context.setOffline(true)
  try {
    for (const route of ['/analysis?run=1', '/reports?snapshot_id=1']) {
      const shell = await page.goto(route)
      expect(shell?.status()).toBe(200)
      expect(shell?.fromServiceWorker()).toBe(true)
      await expect(page).toHaveURL((url) => url.pathname === '/login' && url.searchParams.get('next') === route)
      await expect(page.getByRole('heading', { name: '登录研究工作区' })).toBeVisible()
      await expect(page.getByRole('navigation', { name: '工作区' })).toHaveCount(0)
    }
    for (const path of [sessionPath, healthPath, resultsPath, reportPath, downloadPath]) {
      expect(await browserRead(page, path), path).toBeNull()
    }
    for (const path of ['/analysis/unknown', '/admin/', '/api/v1/library/current']) {
      await expect(page.goto(path), path).rejects.toThrow()
    }
  } finally {
    await context.setOffline(false)
  }

  await page.goto('/analysis')
  await expect(page).toHaveURL(/\/login\?next=/)
  expect((await page.request.get(downloadPath)).status()).toBe(401)
})

test('生产服务仅向登录用户提供区县对比脚本并加载图表', async ({page,request})=>{
  expect((await request.get('/atlas/districts.js')).status()).toBe(404)
  expect((await request.get('/atlas/indicators.json')).status()).toBe(404)
  const script=page.waitForResponse(r=>new URL(r.url()).pathname==='/atlas/districts.js')
  await loginAt(page,'/')
  const response=await script
  expect(response.status()).toBe(200)
  expect(response.headers()['cache-control']).toContain('no-store')
  await expect(page.locator('#yearChart svg')).toBeVisible()
  await page.getByRole('link',{name:'区县对比',exact:true}).click()
  await expect(page.locator('#districtChart svg')).toBeVisible()
  await expect(page.locator('.districtCard').nth(1)).toContainText('225.21')
  await page.keyboard.press('Control+k')
  await page.locator('[data-command-search]').fill('GDP')
  const indicators=page.waitForResponse(r=>new URL(r.url()).pathname==='/atlas/indicators.json')
  await page.getByRole('option',{name:/区县指标库/}).click()
  expect((await indicators).headers()['cache-control']).toContain('no-store')
  await expect(page.getByLabel('研究指标',{exact:true}).locator('option')).toHaveCount(38)
})
