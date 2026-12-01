import { onScopeDispose, ref } from 'vue'
import type { RunReceipt } from '../../api/analysis'
import { ApiError, errorMessage } from '../../api/http'

export function useRunMutation(openRun: (id: number) => Promise<void>) {
  const busy = ref(false), error = ref(''), revision = ref(0)
  const controller = new AbortController()
  onScopeDispose(() => controller.abort())
  let attempt: { body: string; id: string } | null = null

  async function submit(body: unknown, action: (id: string, signal: AbortSignal) => Promise<RunReceipt>) {
    if (busy.value) return
    const encoded = JSON.stringify(body)
    if (attempt?.body !== encoded) attempt = { body: encoded, id: crypto.randomUUID() }
    busy.value = true
    error.value = ''
    try {
      const receipt = await action(attempt.id, controller.signal)
      if (controller.signal.aborted) return
      await openRun(receipt.run_id)
      revision.value++
      attempt = null
    } catch (failure) {
      if (!controller.signal.aborted) error.value = errorMessage(failure)
      if (failure instanceof ApiError && failure.status > 0 && failure.status < 500) attempt = null
    } finally { busy.value = false }
  }

  return { busy, error, revision, submit, signal: controller.signal }
}
