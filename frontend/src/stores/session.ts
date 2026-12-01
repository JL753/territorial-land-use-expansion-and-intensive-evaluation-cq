import { computed, onScopeDispose, ref } from 'vue'
import { defineStore } from 'pinia'
import { ApiError, endSession, errorMessage, jsonPost, onSessionEnded, requestJson, setCsrfToken } from '../api/http'

interface ServerSession {
  authenticated: boolean
  username: string | null
  csrf_token: string
}

export const useSessionStore = defineStore('session', () => {
  const username = ref<string | null>(null)
  const authenticated = computed(() => username.value !== null)
  const checked = ref(false)
  const problem = ref('')
  let pending: Promise<void> | null = null
  let generation = 0

  function assign(session: ServerSession): void {
    if (typeof session.csrf_token !== 'string' || !session.csrf_token) {
      throw new ApiError(200, 'invalid_session', '无法获取会话安全令牌，请重试。')
    }
    username.value = session.authenticated ? session.username : null
    setCsrfToken(session.csrf_token)
    checked.value = true
    problem.value = ''
  }

  onScopeDispose(onSessionEnded(() => {
    generation++
    username.value = null
    checked.value = false
    problem.value = ''
    pending = null
  }))

  function ensureSession(): Promise<void> {
    if (checked.value) return Promise.resolve()
    if (pending) return pending
    const current = generation
    pending = requestJson<ServerSession>('/auth/session').then((session) => {
      if (generation === current) assign(session)
    }).catch((error: unknown) => {
      if (generation === current) problem.value = errorMessage(error)
    }).finally(() => {
      if (generation === current) pending = null
    })
    return pending
  }

  async function login(account: string, password: string): Promise<void> {
    await ensureSession()
    if (!checked.value) throw new ApiError(0, 'session_unavailable', problem.value)
    const session = await requestJson<ServerSession>('/auth/login', jsonPost({ username: account, password }))
    if (!session.authenticated || !session.username) {
      throw new ApiError(200, 'invalid_session', '登录状态未得到服务确认。')
    }
    assign(session)
  }

  async function logout(): Promise<void> {
    await requestJson<void>('/auth/logout', { method: 'POST' })
    endSession()
  }

  return { username, authenticated, checked, problem, ensureSession, login, logout }
})
