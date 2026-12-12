import { isId, isObject, readApproval, readSelection, streamPath, type Approval, type ResultSelection } from './agent'
import { isGISRole, type GISRole } from './gisRoles'
import { ApiError, requestRaw } from './http'

interface EventBase { sequence: number; requestId: string }
interface ToolEvent extends EventBase { role?: GISRole }
export interface ActionEvent extends ToolEvent { kind: 'action'; tool: string; state: 'running' | 'pending_approval'; approval: Approval | null }
export interface ResultEvent extends ToolEvent {
  kind: 'result'; tool: string; snapshotId: number; runId: number | null; elapsedMs: number
  data: Record<string, unknown>; sources: Record<string, unknown>; selection?: ResultSelection | null
}
export interface ErrorEvent extends ToolEvent { kind: 'error'; tool?: string; code: string; message: string }
export type DoneEvent = EventBase & { kind: 'done' } & (
  { status: 'succeeded' } | { status: 'failed'; code: string; message: string }
)
export type AgentEvent = ActionEvent | ResultEvent | ErrorEvent | DoneEvent | (EventBase & { kind: 'delta'; text: string })

const MAX_SEQUENCE = 48 // apps/agent/events.py
const MAX_FRAME = 18 * 1024
const MAX_ATTEMPTS = 5
const invalidFrame = () => new ApiError(0, 'invalid_stream_event', '回复事件格式或范围无效，已停止读取。')
const nonnegative = (value: unknown): value is number => value === 0 || isId(value)

function decode(base: EventBase, kind: string, data: unknown): AgentEvent {
  if (!isObject(data) || data.request_id !== base.requestId) throw invalidFrame()
  const { text, tool, state, approval, snapshot_id, run_id, elapsed_ms, sources, code, message, status, role } = data
  if (role !== undefined && !isGISRole(role)) throw invalidFrame()
  const toolEvent = role === undefined ? base : { ...base, role }
  switch (kind) {
    case 'delta':
      if (typeof text === 'string' && text.length <= 1100) return { ...base, kind, text }
      break
    case 'action': {
      if (typeof tool !== 'string' || (state !== 'running' && state !== 'pending_approval')) break
      const pending = state === 'pending_approval'
      if (pending && (tool !== 'propose_management' || (role !== undefined && role !== 'governance'))) break
      // Older rows have no role. In either case the server must project the approval for this session.
      const proposal = pending ? readApproval(approval) : null
      if (approval !== undefined && !proposal) throw invalidFrame()
      return { ...toolEvent, kind, tool, state, approval: proposal }
    }
    case 'result':
      if (typeof tool === 'string' && isId(snapshot_id) && (run_id === null || isId(run_id))
        && nonnegative(elapsed_ms) && isObject(data.data) && isObject(sources)
        && sources.snapshot_id === snapshot_id && sources.run_id === run_id && sources.role === role) {
        return { ...toolEvent, kind, tool, snapshotId: snapshot_id, runId: run_id, elapsedMs: elapsed_ms,
          data: data.data, sources, selection: data.selection === undefined ? undefined : readSelection(data.selection) }
      }
      break
    case 'error':
      if (typeof code === 'string' && typeof message === 'string' && (tool === undefined || typeof tool === 'string')) {
        return { ...toolEvent, kind, tool, code, message }
      }
      break
    case 'done':
      if (status === 'succeeded') return { ...base, kind, status }
      if (status === 'failed' && typeof code === 'string' && typeof message === 'string') return { ...base, kind, status, code, message }
      break
  }
  throw invalidFrame()
}

function frame(raw: string, requestId: string, cursor: number): AgentEvent | null {
  if (raw.length > MAX_FRAME) throw invalidFrame()
  const fields = new Map<string, string[]>()
  for (const line of raw.split(/\r?\n/)) {
    const colon = line.indexOf(':')
    if (colon <= 0) continue // SSE comments (including heartbeats) do not advance the cursor.
    const name = line.slice(0, colon)
    const value = line.slice(colon + 1).replace(/^ /, '')
    fields.set(name, [...(fields.get(name) ?? []), value])
  }
  if (fields.size === 0) return null
  const id = fields.get('id')
  const kind = fields.get('event')
  const data = fields.get('data')
  if (id?.length !== 1 || !/^[1-9]\d?$/.test(id[0] ?? '') || kind?.length !== 1 || !data?.length) throw invalidFrame()
  const sequence = Number(id[0])
  if (sequence > MAX_SEQUENCE || sequence > cursor + 1) throw invalidFrame()
  if (sequence <= cursor) return null
  let payload: unknown
  try { payload = JSON.parse(data.join('\n')) } catch { throw invalidFrame() }
  return decode({ sequence, requestId }, kind[0] ?? '', payload)
}

async function consume(body: ReadableStream<Uint8Array>, signal: AbortSignal, onFrame: (raw: string) => boolean): Promise<boolean> {
  const reader = body.getReader()
  const stop = () => { void reader.cancel().catch(() => undefined) }
  signal.addEventListener('abort', stop, { once: true })
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (!signal.aborted) {
      const { done, value } = await reader.read()
      if (done || signal.aborted) break
      buffer += decoder.decode(value, { stream: true })
      for (let boundary = /\r?\n\r?\n/.exec(buffer); boundary; boundary = /\r?\n\r?\n/.exec(buffer)) {
        const raw = buffer.slice(0, boundary.index)
        buffer = buffer.slice(boundary.index + boundary[0].length)
        if (onFrame(raw)) return true
      }
      if (buffer.length > MAX_FRAME) throw invalidFrame()
    }
    return false // Discard a partial last frame; the next GET replays it from its persisted beginning.
  } finally {
    signal.removeEventListener('abort', stop)
    stop()
  }
}

function pause(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    if (signal.aborted) { resolve(); return }
    const release = () => {
      clearTimeout(timer)
      signal.removeEventListener('abort', release)
      resolve()
    }
    const timer = setTimeout(release, ms)
    signal.addEventListener('abort', release, { once: true })
  })
}

interface StreamOptions { signal: AbortSignal; lastEventId?: number; onEvent: (value: AgentEvent) => void; onRetry?: () => void }

/** Use Fetch for the EventSource protocol so HTTP failures reach the shared session guard and only verified IDs resume. */
export async function readReplyStream(thread: string, requestId: string, options: StreamOptions): Promise<'done' | 'aborted' | 'closed'> {
  const path = streamPath(thread, requestId)
  const deadline = new AbortController()
  const overall = setTimeout(() => deadline.abort(), 120_000)
  const signal = AbortSignal.any([options.signal, deadline.signal])
  let cursor = options.lastEventId ?? 0
  try {
    for (let attempt = 0; attempt < MAX_ATTEMPTS && !signal.aborted; attempt++) {
      if (attempt) {
        options.onRetry?.()
        await pause(250 * 2 ** (attempt - 1), signal)
        if (signal.aborted) break
      }
      const connection = new AbortController()
      const timer = setTimeout(() => connection.abort(), 33_000)
      const connectionSignal = AbortSignal.any([signal, connection.signal])
      try {
        const headers = new Headers({ Accept: 'text/event-stream' })
        if (cursor > 0) headers.set('Last-Event-ID', String(cursor))
        const response = await requestRaw(path, { signal: connectionSignal, headers })
        if (connectionSignal.aborted) {
          void response.body?.cancel().catch(() => undefined)
          continue
        }
        if (response.status === 204) return 'closed'
        if (!response.body || !/^text\/event-stream(?:;|$)/i.test(response.headers.get('Content-Type') ?? '')) {
          void response.body?.cancel().catch(() => undefined)
          throw new ApiError(0, 'invalid_stream_type', '服务没有返回可读取的事件流。')
        }
        const finished = await consume(response.body, connectionSignal, (raw) => {
          const event = frame(raw, requestId, cursor)
          if (!event) return false
          cursor = event.sequence
          options.onEvent(event)
          return event.kind === 'done'
        })
        if (finished) return 'done'
      } catch (error) {
        if (!connectionSignal.aborted && !(error instanceof TypeError)
          && !(error instanceof ApiError && error.code === 'network_error')) throw error
      } finally { clearTimeout(timer) }
    }
    if (options.signal.aborted) return 'aborted'
    throw new ApiError(0, 'stream_interrupted', '达到连接续读上限。可以继续读取已保存事件；不会重发消息。')
  } finally { clearTimeout(overall) }
}
