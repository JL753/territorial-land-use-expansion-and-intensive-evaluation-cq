import { onScopeDispose, ref, shallowRef, watchEffect } from 'vue'
import { errorMessage, onSessionEnded } from '../../api/http'

export function useAnalysisQuery<T>(read: (signal: AbortSignal) => Promise<T> | null) {
  const data = shallowRef<T | null>(null)
  const loading = ref(false)
  const problem = ref('')
  const revision = ref(0)
  const stop = watchEffect((onCleanup) => {
    // The dependency is intentionally read before starting the request.
    void revision.value
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    data.value = null
    problem.value = ''
    const request = read(controller.signal)
    loading.value = request !== null
    void request?.then((result) => {
      if (!controller.signal.aborted) data.value = result
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) problem.value = errorMessage(error)
    }).finally(() => {
      if (!controller.signal.aborted) loading.value = false
    })
  })
  onScopeDispose(onSessionEnded(() => {
    stop()
    data.value = null
    loading.value = false
    problem.value = ''
  }))
  return { data, loading, problem, reload: () => { revision.value++ } }
}
