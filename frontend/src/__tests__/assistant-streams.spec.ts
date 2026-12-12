import { ApiError, onSessionEnded } from '../api/http'
import { readReplyStream, type AgentEvent } from '../api/streams'

const thread = '11111111-1111-4111-8111-111111111111'
const requestId = '22222222-2222-4222-8222-222222222222'
const frame = (id: number, kind: string, fields: object, request = requestId) =>
  `id: ${id}\r\nevent: ${kind}\r\ndata: ${JSON.stringify({ request_id: request, ...fields })}\r\n\r\n`

function stream(...chunks: string[]) {
  const bytes = new TextEncoder().encode(chunks.join(''))
  return new Response(new ReadableStream<Uint8Array>({
    start(controller) {
      // Split across both record separators and multibyte text.
      for (let n = 0; n < bytes.length; n += 7) controller.enqueue(bytes.slice(n, n + 7))
      controller.close()
    },
  }), { headers: { 'Content-Type': 'text/event-stream; charset=utf-8' } })
}

afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

it('reconnects with the validated Last-Event-ID over GET and keeps a tool error distinct from done', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const requests: Request[] = []
  const action = frame(1, 'action', { tool: 'ranking', state: 'running' })
  const fetchApi = vi.fn(async (request: Request) => {
    requests.push(request)
    return requests.length === 1
      ? stream(': heartbeat\n\n', action, frame(2, 'result', { tool: 'ranking', snapshot_id: 4, run_id: 17,
        data: { rows: [] }, sources: { snapshot_id: 4, run_id: 17 }, elapsed_ms: 12 }), 'id: 3\nevent: delta')
      : stream(action, frame(3, 'error', { tool: 'ranking', code: 'year_unavailable', message: '该期不可用' }),
        frame(4, 'delta', { text: '未找到该期。' }), frame(5, 'done', { status: 'succeeded' }))
  })
  vi.stubGlobal('fetch', fetchApi)
  const events: AgentEvent[] = []
  const read = readReplyStream(thread, requestId, { signal: new AbortController().signal, onEvent: (event) => events.push(event) })
  await vi.advanceTimersByTimeAsync(15_000)
  await expect(read).resolves.toBe('done')
  expect(requests.map((req) => req.headers.get('Last-Event-ID'))).toEqual([null, '2'])
  expect(requests.every((req) => req.method === 'GET' && req.credentials === 'same-origin'
    && req.headers.get('Accept') === 'text/event-stream')).toBe(true)
  expect(new URL(requests[0]!.url).searchParams.get('request_id')).toBe(requestId)
  expect(events.map((event) => event.kind)).toEqual(['action', 'result', 'error', 'delta', 'done'])
  expect(events[0]).not.toHaveProperty('role')
  expect(events[1]).not.toHaveProperty('role')
  expect(events[3]).toMatchObject({ text: '未找到该期。' })
  expect(events[4]).toMatchObject({ status: 'succeeded' })
})

it('keeps declared GIS roles on the existing event stream', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => stream(
    frame(1, 'action', { tool: 'read_result', state: 'running', role: 'evidence' }),
    frame(2, 'result', { tool: 'read_result', role: 'evidence', snapshot_id: 4, run_id: 17,
      data: { rows: [] }, sources: { snapshot_id: 4, run_id: 17, role: 'evidence' }, elapsed_ms: 12 }),
    frame(3, 'error', { tool: 'propose_management', role: 'data', code: 'role_tool_denied', message: '无权调用' }),
    frame(4, 'done', { status: 'succeeded' }),
  )))
  const events: AgentEvent[] = []
  await expect(readReplyStream(thread, requestId, { signal: new AbortController().signal,
    onEvent: (event) => events.push(event) })).resolves.toBe('done')
  expect(events.slice(0, 3)).toMatchObject([{ role: 'evidence' }, { role: 'evidence' }, { role: 'data' }])
})

it.each([
  { role: 'unregistered', sourceRole: 'unregistered' },
  { role: 'evidence', sourceRole: 'spatial' },
])('does not advance the cursor when a result has unsupported or conflicting roles: $role/$sourceRole', async ({ role, sourceRole }) => {
  vi.stubGlobal('fetch', vi.fn(async () => stream(frame(1, 'result', { tool: 'read_result', role,
    snapshot_id: 4, run_id: 17, data: {}, sources: { snapshot_id: 4, run_id: 17, role: sourceRole }, elapsed_ms: 0 }),
  frame(2, 'done', { status: 'succeeded' }))))
  const onEvent = vi.fn()
  await expect(readReplyStream(thread, requestId, { signal: new AbortController().signal, onEvent }))
    .rejects.toMatchObject({ code: 'invalid_stream_event' })
  expect(onEvent).not.toHaveBeenCalled()
})

it('bounds repeated disconnections and does not treat an empty stream as completion', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const fetchApi = vi.fn(async () => stream(': heartbeat\n\n'))
  vi.stubGlobal('fetch', fetchApi)
  const onEvent = vi.fn()
  const read = readReplyStream(thread, requestId, { signal: new AbortController().signal, onEvent }).catch((error: unknown) => error)
  await vi.advanceTimersByTimeAsync(120_000)
  expect(await read).toMatchObject({ code: 'stream_interrupted' })
  expect(fetchApi).toHaveBeenCalledTimes(5)
  expect(onEvent).not.toHaveBeenCalled()
})

it('rejects foreign events instead of advancing the cursor or exposing their contents', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => stream(frame(1, 'delta', { text: 'foreign' }, thread))))
  const onEvent = vi.fn()
  await expect(readReplyStream(thread, requestId, { signal: new AbortController().signal, onEvent }))
    .rejects.toMatchObject({ code: 'invalid_stream_event' })
  expect(onEvent).not.toHaveBeenCalled()
})

it('aborts a pending reader and never reconnects after leaving', async () => {
  const cancel = vi.fn()
  const fetchApi = vi.fn(async () => new Response(new ReadableStream({ cancel }), {
    headers: { 'Content-Type': 'text/event-stream' },
  }))
  vi.stubGlobal('fetch', fetchApi)
  const controller = new AbortController()
  const read = readReplyStream(thread, requestId, { signal: controller.signal, onEvent: vi.fn() })
  await vi.waitFor(() => expect(fetchApi).toHaveBeenCalledTimes(1))
  controller.abort()
  await expect(read).resolves.toBe('aborted')
  expect(cancel).toHaveBeenCalledOnce()
  expect(fetchApi).toHaveBeenCalledTimes(1)
})

it('routes stream 401 through the shared session guard without retrying', async () => {
  const ended = vi.fn()
  const remove = onSessionEnded(ended)
  const fetchApi = vi.fn(async () => Response.json({ code: 'session_required', message: '登录会话已失效。' }, { status: 401 }))
  vi.stubGlobal('fetch', fetchApi)
  try {
    const read = readReplyStream(thread, requestId, { signal: new AbortController().signal, onEvent: vi.fn() })
    await expect(read).rejects.toBeInstanceOf(ApiError)
    expect(fetchApi).toHaveBeenCalledOnce()
    expect(ended).toHaveBeenCalledOnce()
  } finally { remove() }
})
