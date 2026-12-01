import { ref, shallowRef, watchEffect } from 'vue'
import { errorMessage } from '../../api/http'

export function useLibraryPage<T>(load: (page: number, signal: AbortSignal) => Promise<T>) {
  const page = ref(1)
  const data = shallowRef<T>()
  const busy = ref(false)
  const problem = ref('')
  const refreshCount = ref(0)
  watchEffect((cleanup) => {
    void refreshCount.value
    const controller = new AbortController()
    cleanup(() => controller.abort())
    data.value = undefined
    busy.value = true
    problem.value = ''
    void load(page.value, controller.signal).then((result) => {
      if (!controller.signal.aborted) data.value = result
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) problem.value = errorMessage(error)
    }).finally(() => {
      if (!controller.signal.aborted) busy.value = false
    })
  })
  function refresh() { refreshCount.value++ }
  return { page, data, busy, problem, refresh }
}
