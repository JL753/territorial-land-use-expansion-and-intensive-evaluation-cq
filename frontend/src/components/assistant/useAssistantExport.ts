import { onScopeDispose, ref, watch, type Ref } from 'vue'
import { agentApi, isId, type AuditEntry, type Message } from '../../api/agent'
import { ApiError, errorMessage, onSessionEnded } from '../../api/http'

function saveJson(name: string, data: unknown) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.append(link)
  try { link.click() } finally { link.remove(); setTimeout(() => URL.revokeObjectURL(url), 0) }
}

async function collect<T>(read: (page: number) => Promise<{ rows: T[]; next: number | null }>, signal: AbortSignal): Promise<T[]> {
  const rows: T[] = []
  let page = 1
  for (let collected = 0; collected < 200; collected++) {
    signal.throwIfAborted()
    const batch = await read(page)
    rows.push(...batch.rows)
    if (batch.next === null) return rows
    if (!isId(batch.next) || batch.next !== page + 1) break
    page = batch.next
  }
  throw new ApiError(0, 'export_size', '导出超出安全分页上限或分页无效；未下载不完整的记录。')
}

export function useAssistantExport(thread?: Ref<string | null>) {
  const busy = ref(false)
  const problem = ref('')
  let request: AbortController | undefined
  function reset() { request?.abort(); busy.value = false; problem.value = '' }
  onScopeDispose(reset)
  onScopeDispose(onSessionEnded(reset))
  if (thread) watch(thread, reset, { flush: 'sync' })

  async function download() {
    if (busy.value) return
    const id = thread?.value
    if (thread && !id) return
    const controller = new AbortController()
    const { signal } = controller
    request = controller
    busy.value = true
    problem.value = ''
    try {
      if (id) {
        const first = await agentApi.export(id, 1, signal)
        const messages = await collect<Message>(async (page) => {
          const batch = page === 1 ? first : await agentApi.export(id, page, signal)
          if (batch.thread.id !== id) throw new ApiError(0, 'export_scope', '导出会话与选中的会话不一致。')
          return { rows: batch.messages, next: batch.next }
        }, signal)
        if (!signal.aborted) saveJson(`agent-thread-${id}.json`, { thread: first.thread, count: messages.length, messages })
      } else {
        const records = await collect<AuditEntry>(async (page) => {
          const batch = await agentApi.audit(page, signal)
          return { rows: batch.results, next: batch.next }
        }, signal)
        if (!signal.aborted) saveJson('agent-audit.json', { count: records.length, records })
      }
    } catch (error) {
      if (!signal.aborted) problem.value = errorMessage(error)
    } finally { if (!signal.aborted) busy.value = false }
  }
  return { busy, problem, download }
}
