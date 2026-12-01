import { apiUrl, guardedFetch, requestJson, setCsrfToken } from '../api/http'

afterEach(() => {
  setCsrfToken('')
  vi.unstubAllGlobals()
})

describe('同源 API 客户端', () => {
  it('拒绝绕出 API 前缀或向其他来源发送请求', async () => {
    const fetchApi = vi.fn()
    vi.stubGlobal('fetch', fetchApi)
    expect(() => apiUrl('/../../private')).toThrow('无效的接口地址')
    await expect(guardedFetch(new Request('https://external.invalid/api/v1/library/current'))).rejects.toThrow('无效的接口地址')
    expect(fetchApi).not.toHaveBeenCalled()
  })

  it('非安全请求带当前 CSRF，不缓存私有响应也不跟随重定向', async () => {
    setCsrfToken('test-csrf')
    const fetchApi = vi.fn(async (request: Request) => {
      expect(request.headers.get('X-CSRFToken')).toBe('test-csrf')
      expect(request.cache).toBe('no-store')
      expect(request.redirect).toBe('error')
      return new Response(null, { status: 204 })
    })
    vi.stubGlobal('fetch', fetchApi)
    await requestJson('/auth/logout', { method: 'POST' })
    expect(fetchApi).toHaveBeenCalledTimes(1)
  })
})
