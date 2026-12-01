import { computed, onScopeDispose, shallowRef, watch, type Ref } from 'vue'
import { agentApi, isUuid, type Message, type ReplyInput, type ReplyScope } from '../../api/agent'
import { ApiError, errorMessage, onSessionEnded } from '../../api/http'
import { readReplyStream, type AgentEvent } from '../../api/streams'

export type ReplyPhase = 'submitting' | 'reading' | 'reconnecting' | 'succeeded' | 'failed' | 'interrupted'
export interface ReplyView {
  id: string
  jobId: string | null
  scope: ReplyScope
  question: string | null
  text: string
  events: AgentEvent[]
  cursor: number
  phase: ReplyPhase
  problem: string
}

const blank = (id: string, scope: ReplyScope, jobId: string | null, question: string | null, phase: ReplyPhase): ReplyView =>
  ({ id, scope, jobId, question, phase, text: '', events: [], cursor: 0, problem: '' })

export function useAssistantReply(thread: Ref<string | null>, refreshHistory: () => void, refreshStatus: () => void) {
  const active = shallowRef<ReplyView | null>(null)
  let current: AbortController | undefined

  function reset() { current?.abort(); active.value = null }
  function replace(value: ReplyView) {
    current?.abort()
    current = new AbortController()
    active.value = value
    return current.signal
  }
  onScopeDispose(reset)
  onScopeDispose(onSessionEnded(reset))
  watch(thread, reset, { flush: 'sync' })
  const busy = computed(() => active.value && ['submitting', 'reading', 'reconnecting'].includes(active.value.phase))

  function update(next: Partial<ReplyView>, signal: AbortSignal) {
    if (!signal.aborted && active.value) active.value = { ...active.value, ...next }
  }
  function receive(event: AgentEvent, signal: AbortSignal) {
    const reply = active.value
    if (!reply || signal.aborted) return
    const next: Partial<ReplyView> = { cursor: event.sequence, phase: 'reading' }
    if (event.kind === 'delta') next.text = reply.text + event.text
    else next.events = [...reply.events, event]
    if (event.kind === 'done') {
      next.phase = event.status
      next.problem = event.status === 'failed' ? event.message : ''
      refreshHistory()
      if (event.status === 'failed' && event.code === 'local_model_unavailable') refreshStatus()
    }
    update(next, signal)
  }
  async function reread(id: string, reply: ReplyView, signal: AbortSignal) {
    try {
      const end = await readReplyStream(id, reply.id, { signal, lastEventId: reply.cursor,
        onEvent: (event) => receive(event, signal), onRetry: () => update({ phase: 'reconnecting' }, signal) })
      if (end === 'closed') update({ phase: 'interrupted', problem: '服务已结束此流，但未读到完成事件。请核对历史或审计。' }, signal)
    } catch (error) {
      if (signal.aborted) return
      update({ phase: 'interrupted', problem: errorMessage(error) }, signal)
      if (!(error instanceof ApiError) || error.code !== 'stream_interrupted' || !reply.jobId) return
      try {
        const job = await agentApi.job(reply.jobId, signal)
        if (job.status === 'failed') update({ phase: 'failed', problem: job.error?.message || '后台任务失败，未收到完成事件。' }, signal)
      } catch { /* The saved transport error remains visible when job status is unavailable. */ }
    }
  }
  async function send(scope: ReplyScope, question: string) {
    const id = thread.value
    if (!id || busy.value || !question.trim()) return
    const input: ReplyInput = { request_id: crypto.randomUUID(), text: question, ...scope }
    const reply = blank(input.request_id, scope, null, question, 'submitting')
    const signal = replace(reply)
    try {
      const ticket = await agentApi.reply(id, input, signal)
      if (signal.aborted) return
      if (ticket.request_id !== input.request_id || !isUuid(ticket.job_id)) throw new ApiError(0, 'invalid_ticket', '无法核对提交回执。')
      const reading = { ...reply, jobId: ticket.job_id, phase: 'reading' as const }
      update(reading, signal)
      await reread(id, reading, signal)
    } catch (error) {
      if (signal.aborted) return
      const uncertain = !(error instanceof ApiError) || error.status === 0 || (error.status >= 500 && error.status !== 503)
      update({ phase: uncertain ? 'interrupted' : 'failed', problem: uncertain
        ? `提交结果未知。请先续读核对；不会重发。${errorMessage(error)}` : errorMessage(error) }, signal)
      if (error instanceof ApiError && error.code === 'cloud_unavailable') refreshStatus()
    }
  }
  function history(message: Message) {
    const id = thread.value
    if (!id || active.value?.id === message.request_id) return
    const scope: ReplyScope = { snapshot_id: message.snapshot_id, run_id: message.run_id,
      provider: message.provider, share_scope: message.share_scope }
    const reply = blank(message.request_id, scope, message.job_id, null, 'reading')
    void reread(id, reply, replace(reply))
  }
  function resume() {
    const id = thread.value
    const reply = active.value
    if (!id || reply?.phase !== 'interrupted') return
    const reading: ReplyView = { ...reply, phase: 'reading', problem: '' }
    void reread(id, reading, replace(reading))
  }

  return { active, busy, send, history, resume }
}
