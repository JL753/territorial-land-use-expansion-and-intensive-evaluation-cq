const apiPrefix = '/api/v1'
const safeMethods = new Set(['GET', 'HEAD', 'OPTIONS'])
let csrfToken = ''
let tokenGeneration = 0
const sessionEndListeners = new Set<() => void>()

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly fields: Record<string, unknown>

  constructor(status: number, code: string, message: string, fields: Record<string, unknown> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
  }
}

export function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown> : {}
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : '请求未完成，请稍后重试。'
}

export function setCsrfToken(token: string): void {
  csrfToken = token
  tokenGeneration++
}

export function applyCsrf(headers: Headers): void {
  if (csrfToken) headers.set('X-CSRFToken', csrfToken)
}

export function onSessionEnded(listener: () => void): () => void {
  sessionEndListeners.add(listener)
  return () => { sessionEndListeners.delete(listener) }
}

export function endSession(): void {
  setCsrfToken('')
  for (const listener of sessionEndListeners) listener()
}

export function apiUrl(path: `/${string}`): URL {
  const url = new URL(`${apiPrefix}${path}`, location.origin)
  if (url.origin !== location.origin || !url.pathname.startsWith(`${apiPrefix}/`)) {
    throw new ApiError(0, 'invalid_path', '无效的接口地址。')
  }
  return url
}

export async function guardedFetch(request: Request): Promise<Response> {
  const url = new URL(request.url)
  if (url.origin !== location.origin || !url.pathname.startsWith(`${apiPrefix}/`)) {
    throw new ApiError(0, 'invalid_path', '无效的接口地址。')
  }
  const generation = tokenGeneration
  if (!safeMethods.has(request.method)) applyCsrf(request.headers)
  let response: Response
  try {
    response = await fetch(request)
  } catch (error) {
    if (request.signal.aborted) throw error
    throw new ApiError(0, 'network_error', '无法连接到服务，请检查连接后重试。')
  }
  if (response.status === 401 && url.pathname !== `${apiPrefix}/auth/login` && generation === tokenGeneration) {
    endSession()
  }
  return response
}

export function apiError(status: number, payload: unknown): ApiError {
  const { code, message, fields } = asRecord(payload)
  const fallback = status === 403 ? '没有执行此操作的权限。' : `请求失败（HTTP ${status}）。`
  const text = code === 'csrf_failed' ? '安全令牌校验失败，请刷新页面后重试。'
    : typeof message === 'string' && message ? message : fallback
  return new ApiError(status, typeof code === 'string' ? code : 'api_error', text, asRecord(fields))
}

export async function requestRaw(path: `/${string}`, init: RequestInit = {}): Promise<Response> {
  const response = await guardedFetch(new Request(apiUrl(path), {
    ...init, credentials: 'same-origin', redirect: 'error', cache: 'no-store',
  }))
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null)
    throw apiError(response.status, payload)
  }
  return response
}

export async function requestJson<T>(path: `/${string}`, init: RequestInit = {}): Promise<T> {
  const response = await requestRaw(path, init)
  if (response.status === 204) return undefined as T
  try {
    return await response.json() as T
  } catch {
    throw new ApiError(response.status, 'invalid_response', '服务返回了不可读取的数据。')
  }
}

export function jsonPost(body: unknown, signal?: AbortSignal): RequestInit {
  return { method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}
