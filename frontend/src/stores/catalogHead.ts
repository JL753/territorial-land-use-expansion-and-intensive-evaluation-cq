import { onScopeDispose, ref } from 'vue'
import { defineStore } from 'pinia'
import { errorMessage, onSessionEnded, requestJson } from '../api/http'

export interface CatalogHead {
  snapshot_id: number
  revision: number
}

export const useCatalogHeadStore = defineStore('catalogHead', () => {
  const head = ref<CatalogHead | null>(null)
  const problem = ref('')
  let inflight: AbortController | undefined

  function clear() {
    inflight?.abort()
    head.value = null
    problem.value = ''
  }
  onScopeDispose(onSessionEnded(clear))
  onScopeDispose(clear)

  async function refresh(): Promise<CatalogHead | null> {
    inflight?.abort()
    const controller = new AbortController()
    inflight = controller
    problem.value = ''
    try {
      const result = await requestJson<CatalogHead>('/library/current', { signal: controller.signal })
      if (!controller.signal.aborted) head.value = result
      return head.value
    } catch (error) {
      if (!controller.signal.aborted) problem.value = errorMessage(error)
      return null
    }
  }

  return { head, problem, refresh }
})
