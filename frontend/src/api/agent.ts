import { apiQuery } from './analysis'
import { ApiError, asRecord, jsonPost, requestJson } from './http'
import type { Job } from './library'

export type Provider = 'ollama' | 'cloud'
export type ShareScope = '' | 'approved-summary'
export interface AgentStatus {
  local_available: boolean
  cloud_enabled: boolean
  sandbox_available: boolean
  reason: string
}
export interface Thread { id: string; title: string; created_at: string }
export interface ReplyScope { snapshot_id: number; run_id: number | null; provider: Provider; share_scope: ShareScope }
export interface ReplyInput extends ReplyScope { request_id: string; text: string }
export interface Ticket { request_id: string; job_id: string }
export interface Message extends ReplyInput {
  id: number
  role: 'user' | 'assistant'
  job_id: string
  created_at: string
}
export interface AgentPage<T> { count: number; next: number | null; results: T[] }
export interface ThreadExport { thread: Thread; count: number; next: number | null; messages: Message[] }
export interface AuditEntry {
  id: number
  request_id: string
  thread_id: string
  actor_id: number
  trace_id?: string
  layer: string
  action: string
  state: string
  elapsed_ms: number
  model: string
  summary: string
  sources: Record<string, unknown>
  created_at: string
}

export const managementActions = {
  activate_snapshot: '切换资料快照', rollback_snapshot: '回滚资料快照',
  resolve_conflict: '处理资料冲突', import_staged: '提交暂存导入',
} as const
export interface Approval {
  id: string
  action: keyof typeof managementActions
  parameters: Record<string, unknown>
  base_revision: number
  expires_at: string
  summary: string
}
export type Decision = 'approve' | 'reject'
export interface DecisionReceipt {
  status: 'accepted' | 'rejected'
  result: { snapshot_id?: number; revision?: number; batch_id?: number; job_id?: string | null } | null
}
export interface ResultSelection {
  type: 'selection'
  snapshot_id: number
  run_id: number
  region_code: string | null
  year: number | null
  metric: string
}

export const isUuid = (value: unknown): value is string => typeof value === 'string'
  && /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i.test(value)
export const isDigest = (value: unknown): value is string => typeof value === 'string' && /^[\da-f]{64}$/.test(value)
export const isId = (value: unknown): value is number => typeof value === 'number' && Number.isSafeInteger(value) && value > 0
export const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

export function readSelection(value: unknown): ResultSelection | null {
  const { type, snapshot_id, run_id, region_code, year, metric } = asRecord(value)
  if (type !== 'selection' || !isId(snapshot_id) || !isId(run_id)
    || (region_code !== null && !(typeof region_code === 'string' && /^\d{6}$/.test(region_code)))
    || (year !== null && !(isId(year) && year <= 9999))
    || typeof metric !== 'string' || !/^[\w-]{1,64}$/.test(metric)) return null
  return { type, snapshot_id, run_id, region_code, year, metric }
}

function isManagementAction(value: unknown): value is Approval['action'] {
  return typeof value === 'string' && Object.hasOwn(managementActions, value)
}

export function readApproval(value: unknown): Approval | null {
  const { id, action, parameters, base_revision, expires_at, summary } = asRecord(value)
  if (!isUuid(id) || !isManagementAction(action) || !isObject(parameters)
    || !(base_revision === 0 || isId(base_revision))
    || typeof expires_at !== 'string' || !Number.isFinite(Date.parse(expires_at))
    || typeof summary !== 'string' || !summary.trim()) return null
  return { id, action, parameters, base_revision, expires_at, summary }
}

function idSegment(id: string): string {
  if (!isUuid(id)) throw new ApiError(0, 'invalid_agent_id', '会话或任务标识无效。')
  return id
}
const threads = '/agent/threads'
const threadPath = (id: string) => `${threads}/${idSegment(id)}` as const

export function streamPath(thread: string, requestId: string): `/agent/threads/${string}` {
  return `${threadPath(thread)}/stream${apiQuery({ request_id: idSegment(requestId) })}`
}

export const agentApi = {
  status: (signal?: AbortSignal) => requestJson<AgentStatus>('/agent/status', { signal }),
  threads: (page: number, signal?: AbortSignal) => requestJson<AgentPage<Thread>>(`${threads}?page=${page}`, { signal }),
  createThread: (title: string, signal?: AbortSignal) =>
    requestJson<Thread>(threads, jsonPost(title.trim() ? { title: title.trim() } : {}, signal)),
  messages: (thread: string, page: number, signal?: AbortSignal) =>
    requestJson<AgentPage<Message>>(`${threadPath(thread)}/messages?page=${page}`, { signal }),
  reply: (thread: string, input: ReplyInput, signal?: AbortSignal) =>
    requestJson<Ticket>(`${threadPath(thread)}/messages`, jsonPost(input, signal)),
  export: (thread: string, page: number, signal?: AbortSignal) =>
    requestJson<ThreadExport>(`${threadPath(thread)}/export?page=${page}`, { signal }),
  audit: (page: number, signal?: AbortSignal) => requestJson<AgentPage<AuditEntry>>(`/agent/audit?page=${page}`, { signal }),
  decide: (approvalId: string, decision: Decision, signal?: AbortSignal) =>
    requestJson<DecisionReceipt>(`/agent/approvals/${idSegment(approvalId)}/decision`, jsonPost({ decision }, signal)),
  job: (jobId: string, signal?: AbortSignal) => requestJson<Job>(`/jobs/${idSegment(jobId)}`, { signal }),
}
