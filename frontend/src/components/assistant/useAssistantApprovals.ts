import { onScopeDispose, shallowRef } from 'vue'
import { agentApi, isId, isUuid, type Approval, type Decision, type DecisionReceipt } from '../../api/agent'
import { ApiError, errorMessage, onSessionEnded } from '../../api/http'
import { useCatalogHeadStore } from '../../stores/catalogHead'
import { useToastStore } from '../../stores/toasts'

export type ApprovalState = { status: 'submitting' } | { status: 'failed'; message: string }
  | { status: 'accepted' | 'rejected'; effect: DecisionReceipt['result'] }

export function useAssistantApprovals(refreshVersions: () => void) {
  const entries = shallowRef<Record<string, ApprovalState>>({})
  const pending = new Set<AbortController>()
  const catalog = useCatalogHeadStore()
  const toasts = useToastStore()
  const reset = () => {
    for (const controller of pending) controller.abort()
    pending.clear()
    entries.value = {}
  }
  onScopeDispose(reset)
  onScopeDispose(onSessionEnded(reset))

  async function decide(approval: Approval, decision: Decision) {
    if (entries.value[approval.id] || !isUuid(approval.id) || Date.parse(approval.expires_at) <= Date.now()) return
    const controller = new AbortController()
    const { signal } = controller
    pending.add(controller)
    const set = (state: ApprovalState) => {
      if (!signal.aborted) entries.value = { ...entries.value, [approval.id]: state }
    }
    set({ status: 'submitting' })
    try {
      const receipt = await agentApi.decide(approval.id, decision, signal)
      if (signal.aborted) return
      if ((decision === 'approve' && receipt.status !== 'accepted') || (decision === 'reject' && receipt.status !== 'rejected')) {
        throw new ApiError(0, 'invalid_decision_receipt', '无法核对服务器审批回执。')
      }
      set({ status: receipt.status, effect: receipt.result })
      toasts.notify(receipt.status === 'accepted' ? '已收到批准回执，执行状态见调用过程。' : '已拒绝该提议，未执行。', 'success')
      if (receipt.status === 'accepted' && isId(receipt.result?.snapshot_id)) {
        refreshVersions()
        void catalog.refresh()
      }
    } catch (error) {
      if (signal.aborted) return
      const uncertain = !(error instanceof ApiError) || error.status === 0 || error.status >= 500
      set({ status: 'failed', message: uncertain ? '无法核实审批结果。请查看审计；不会自动重试。' : errorMessage(error) })
      if (error instanceof ApiError && error.code === 'catalog_changed') void catalog.refresh()
    } finally { pending.delete(controller) }
  }

  return { entries, decide }
}
