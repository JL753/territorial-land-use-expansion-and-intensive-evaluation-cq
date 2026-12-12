import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, disposePinia, type Pinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useSessionStore } from '../stores/session'
import { useSelectionStore } from '../stores/selection'
import AssistantPage from '../views/AssistantPage.vue'

const thread = '11111111-1111-4111-8111-111111111111'
const requestId = '22222222-2222-4222-8222-222222222222'
const jobId = '33333333-3333-4333-8333-333333333333'
const approvalId = '44444444-4444-4444-8444-444444444444'
const created_at = '2026-11-28T00:00:00Z'
const info = { id: thread, title: '研究会话', created_at }
const run = { run_id: 17, snapshot_id: 4, boundary_edition_id: 3, title: '合成集约评价', status: 'succeeded', method_version: 'topsis-v1',
  available_years: [2020], region_codes: ['500101'], metrics: [{ key: 'topsis_rank', label: '排名', unit: '名', years: [2020], min: 1, max: 1 }] }
const selection = { type: 'selection', snapshot_id: 4, run_id: 17, year: 2020, region_code: '500101', metric: 'topsis_rank' }
const evidenceKey = 'e'.repeat(64)
const evidenceRow = { ...selection, value: 1, start_year: null, unit: '名', evidence_key: evidenceKey }
const evidenceSources = { snapshot_id: 4, run_id: 17, role: 'evidence', method_version: 'topsis-v1', boundary_edition_id: 3, evidence_keys: [evidenceKey] }
const evidenceBody = { run_id: 17, snapshot_id: 4, evidence_key: evidenceKey, method_version: 'topsis-v1',
  details: { year: 2020, region_code: '500101', start_year: null }, links: [], inputs: [
    { asset_sha256: 'a'.repeat(64), location: { sheet: '合成来源', row: 2 }, conversion: '原值转换' },
  ] }
let page: VueWrapper | undefined
let pinia: Pinia | undefined

function items<T>(...results: T[]) { return { results, count: results.length, next: null } }
function frame(id: number, kind: string, fields: object, request = requestId) {
  return `id: ${id}\nevent: ${kind}\ndata: ${JSON.stringify({ request_id: request, ...fields })}\n\n`
}
function sse(...frames: string[]) { return new Response(frames.join(''), { headers: { 'Content-Type': 'text/event-stream' } }) }
function approval() {
  return { id: approvalId, action: 'activate_snapshot', base_revision: 2, expires_at: new Date(Date.now() + 60_000).toISOString(),
    parameters: { snapshot_id: 7 }, summary: '将共享工作区切换到 #7；不删除历史成果。' }
}

afterEach(() => {
  page?.unmount()
  if (pinia) disposePinia(pinia)
  page = undefined
  pinia = undefined
  vi.unstubAllGlobals()
})

async function open(options: {
  offline?: boolean; historical?: boolean; seedRun?: boolean; intercept?: (request: Request) => Response | undefined | Promise<Response | undefined>
} = {}) {
  const calls = vi.fn(async (request: Request) => {
    const injected = await options.intercept?.(request)
    if (injected) return injected
    const path = new URL(request.url).pathname.replace('/api/v1', '')
    switch (path) {
      case '/auth/session': return Response.json({ authenticated: true, username: '合成测试', csrf_token: 'fixture-token' })
      case '/auth/logout': return new Response(null, { status: 204 })
      case '/library/current': return Response.json({ snapshot_id: 4, revision: 2 })
      case '/library/versions': return Response.json({ ...items({ snapshot_id: 4, revision: 2, summary: '合成基准', created_at }), snapshot_id: 4, revision: 2 })
      case '/analysis/runs': return Response.json(items(run))
      case '/analysis/runs/17': return Response.json(run)
      case '/analysis/runs/17/rows': return Response.json(items(evidenceRow))
      case '/analysis/runs/17/evidence': return Response.json(evidenceBody)
      case '/agent/status': return Response.json({ local_available: !options.offline, cloud_enabled: true, sandbox_available: false,
        reason: options.offline ? '本地 Ollama 不可用，未调用云端。' : '研究代码执行已禁用。' })
      case '/agent/threads': return Response.json(request.method === 'POST' ? info : items(info), { status: request.method === 'POST' ? 201 : 200 })
      case `/agent/threads/${thread}/messages`: return request.method === 'GET'
        ? Response.json(options.historical ? items({ id: 1, request_id: requestId, job_id: jobId, provider: 'ollama', share_scope: '',
          snapshot_id: 4, run_id: 17, role: 'user', text: '已保存问题', created_at }) : items())
        : Response.json({ request_id: (await request.json()).request_id, job_id: jobId }, { status: 202 })
      default: throw new Error(`Unexpected request: ${request.method} ${path}`)
    }
  })
  vi.stubGlobal('fetch', calls)
  pinia = createPinia()
  if (options.seedRun) useSelectionStore(pinia).applyRun({ ...run, status: 'succeeded' })
  const session = useSessionStore(pinia)
  await session.ensureSession()
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/assistant', component: AssistantPage }, { path: '/map', component: { template: '<p>地图</p>' } },
    { path: '/analysis', component: { template: '<p>分析</p>' } }, { path: '/data', component: { template: '<p>资料</p>' } },
  ] })
  await router.push('/assistant')
  page = mount(AssistantPage, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return { page, calls, router, session }
}

it('requires an explicit cloud choice and per-request summary consent when Ollama is offline', async () => {
  const posted: unknown[] = []
  const { page, calls } = await open({ offline: true, seedRun: true, intercept: async (request) => {
    const url = new URL(request.url)
    if (url.pathname.endsWith('/messages') && request.method === 'POST') {
      expect(request.headers.get('X-CSRFToken')).toBe('fixture-token')
      const data = await request.json() as { request_id: string }
      posted.push(data)
      return Response.json({ request_id: data.request_id, job_id: jobId }, { status: 202 })
    }
    if (url.pathname.endsWith('/stream')) return sse(frame(1, 'done', { status: 'succeeded' }, url.searchParams.get('request_id') ?? ''))
  } })
  const form = page.get('[data-testid="assistant-composer"]')
  await form.get('textarea').setValue('概括这些成果')
  await form.trigger('submit')
  expect(posted).toHaveLength(0)
  expect(page.text()).toContain('本地 Ollama 不可用')
  expect(page.text()).toContain('不发送问题原文')
  expect(page.find('a[href="/analysis"]').exists()).toBe(true)
  expect(page.find('button[data-action="execute-code"]').exists()).toBe(false)
  await form.get('input[value="cloud"]').setValue(true)
  await form.trigger('submit')
  expect(posted).toHaveLength(0)
  await form.get('input[name="share_scope"]').setValue(true)
  await form.trigger('submit')
  await flushPromises()
  expect(posted).toEqual([expect.objectContaining({ provider: 'cloud', share_scope: 'approved-summary', snapshot_id: 4, run_id: 17 })])
  await form.get('textarea').setValue('另一条消息')
  await form.trigger('submit')
  expect(posted).toHaveLength(1)
  expect(calls.mock.calls.every(([request]) => !request.url.endsWith('/research'))).toBe(true)
})

it.each([
  { decision: 'approve', body: { status: 'accepted', result: { snapshot_id: 7, revision: 3 } }, expected: '当前快照 #7' },
  { decision: 'reject', body: { status: 'rejected', result: null }, expected: '已拒绝' },
  { decision: 'approve', body: { code: 'catalog_changed', message: '目录已变化，未执行此决定。' }, status: 409, expected: '目录已变化' },
  { decision: 'approve', body: { code: 'approval_expired', message: '确认已过期。' }, status: 410, expected: '确认已过期' },
])('requires a human decision and never reuses the proposal: $expected', async ({ decision, body, status, expected }) => {
  const decisions: unknown[] = []
  const { page } = await open({ historical: true, intercept: async (request) => {
    if (request.url.endsWith(`/approvals/${approvalId}/decision`)) {
      expect(request.headers.get('X-CSRFToken')).toBe('fixture-token')
      decisions.push(await request.json())
      return Response.json(body, { status: status ?? 200 })
    }
    if (new URL(request.url).pathname.endsWith('/stream')) return sse(
      frame(1, 'action', { tool: 'propose_management', state: 'pending_approval', approval: approval() }), frame(2, 'done', { status: 'succeeded' }),
    )
  } })
  await page.get('[data-action="read-turn"]').trigger('click')
  await flushPromises()
  const proposal = page.get('[data-testid="assistant-approval"]')
  expect(proposal.text()).toContain('不删除历史成果')
  expect(decisions).toHaveLength(0)
  await proposal.get(`[data-decision="${decision}"]`).trigger('click')
  await flushPromises()
  expect(decisions).toEqual([{ decision }])
  expect(proposal.text()).toContain(expected)
  expect(proposal.find('[data-decision="approve"]').exists()).toBe(false)
})

it('does not surface approval buttons for projected events in a different session and clears protected data on logout', async () => {
  const cancel = vi.fn()
  const { page, session } = await open({ historical: true, intercept: (request) => {
    if (new URL(request.url).pathname.endsWith('/stream')) return new Response(new ReadableStream({
      start: (controller) => controller.enqueue(new TextEncoder().encode(frame(1, 'action', { tool: 'propose_management', state: 'pending_approval' }))), cancel,
    }), { headers: { 'Content-Type': 'text/event-stream' } })
  } })
  await page.get('[data-action="read-turn"]').trigger('click')
  await flushPromises()
  expect(page.text()).toContain('审批仅限发起时的登录会话')
  expect(page.find('[data-decision="approve"]').exists()).toBe(false)
  await session.logout()
  await flushPromises()
  expect(cancel).toHaveBeenCalledOnce()
  expect(page.text()).not.toContain('已保存问题')
})

it('never offers a human decision from a non-governance role', async () => {
  const { page, calls } = await open({ historical: true, intercept: (request) => {
    if (new URL(request.url).pathname.endsWith('/stream')) return sse(
      frame(1, 'action', { tool: 'propose_management', role: 'data', state: 'pending_approval', approval: approval() }),
      frame(2, 'done', { status: 'succeeded' }),
    )
  } })
  await page.get('[data-action="read-turn"]').trigger('click')
  await flushPromises()
  expect(page.find('[data-decision]').exists()).toBe(false)
  expect(calls.mock.calls.every(([request]) => !request.url.includes('/decision'))).toBe(true)
})

it.each([true, false])('only links a verified result to the real map (in scope: %s)', async (valid) => {
  const { page, router } = await open({ historical: true, intercept: (request) => {
    if (new URL(request.url).pathname.endsWith('/stream')) return sse(frame(1, 'result', { tool: 'ranking', snapshot_id: 4,
      run_id: 17, elapsed_ms: 8, data: { rows: [evidenceRow] },
      sources: { snapshot_id: 4, run_id: 17, evidence_keys: [evidenceKey] },
      selection: { ...selection, region_code: valid ? '500101' : '500102' },
    }), frame(2, 'done', { status: 'succeeded' }))
  } })
  await page.get('[data-action="read-turn"]').trigger('click')
  await flushPromises()
  await page.get('[data-action="verify-citation"]').trigger('click')
  await flushPromises()
  if (!valid) {
    expect(page.text()).toContain('不在该运行的区县范围')
    expect(page.find('[data-action="open-map"]').exists()).toBe(false)
    return
  }
  expect(page.text()).toContain('合成来源')
  await page.get('[data-action="open-map"]').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/map')
  expect(router.currentRoute.value.query).toEqual({ snapshot_id: '4', run_id: '17', region_code: '500101', year: '2020', metric: 'topsis_rank' })
})

it.each(['read_result', 'verify_evidence'])('shows role and verifies registered rows for %s', async (tool) => {
  const { page } = await open({ historical: true, intercept: (request) => {
    if (new URL(request.url).pathname.endsWith('/stream')) return sse(
      frame(1, 'result', { tool, role: 'evidence', snapshot_id: 4, run_id: 17, elapsed_ms: 8,
        data: { rows: [evidenceRow] }, sources: evidenceSources, selection }),
      frame(2, 'delta', { text: '合成结果回复' }), frame(3, 'done', { status: 'succeeded' }),
    )
  } })
  await page.get('[data-action="read-turn"]').trigger('click')
  await flushPromises()
  const trace = page.get('[data-event="result"]')
  expect(trace.text()).toContain('证据核验')
  expect(trace.text()).toContain('topsis-v1')
  expect(trace.text()).toContain('8 ms')
  expect(page.text()).toContain(tool === 'verify_evidence' ? '已核验证据摘要' : '模型说明')
  await trace.get('[data-action="verify-citation"]').trigger('click')
  await flushPromises()
  expect(trace.text()).toContain('合成来源')
  expect(trace.find('[data-action="open-map"]').exists()).toBe(true)
})

it.each(['method', 'row'])('leaves the map unlinked when an evidence citation fails the %s check', async (mismatch) => {
  const { page, calls } = await open({ historical: true, intercept: (request) => {
    const path = new URL(request.url).pathname
    if (path.endsWith('/evidence') && mismatch === 'method') return Response.json({ ...evidenceBody, method_version: 'other' })
    if (path.endsWith('/stream')) return sse(
      frame(1, 'result', { tool: 'verify_evidence', role: 'evidence', snapshot_id: 4, run_id: 17, elapsed_ms: 8,
        data: { rows: [mismatch === 'row' ? { ...evidenceRow, value: 2 } : evidenceRow] }, sources: evidenceSources, selection }),
      frame(2, 'done', { status: 'succeeded' }),
    )
  } })
  await page.get('[data-action="read-turn"]').trigger('click')
  await flushPromises()
  await page.get('[data-action="verify-citation"]').trigger('click')
  await flushPromises()
  expect(page.get('[data-event="result"] [role="alert"]').text()).toContain(mismatch === 'method' ? '来源' : '结果行')
  expect(page.find('[data-action="open-map"]').exists()).toBe(false)
  if (mismatch === 'row') expect(calls.mock.calls.every(([request]) => !new URL(request.url).pathname.endsWith('/evidence'))).toBe(true)
})

it('renders model formatting without interpreting HTML or model-supplied links', async () => {
  const { page } = await open({ historical: true, intercept: (request) => {
    if (new URL(request.url).pathname.endsWith('/stream')) return sse(frame(1, 'delta', {
      text: '**已核查**\n\n- 2020 年\n- <img src=x>\n\n[外链](javascript:alert(1))',
    }), frame(2, 'done', { status: 'succeeded' }))
  } })
  await page.get('[data-action="read-turn"]').trigger('click')
  await flushPromises()
  const answer = page.get('[data-testid="assistant-reply-text"]')
  expect(answer.get('strong').text()).toBe('已核查')
  expect(answer.findAll('ul li')).toHaveLength(2)
  expect(answer.find('img, a').exists()).toBe(false)
  expect(answer.text()).toContain('<img src=x>')
})
