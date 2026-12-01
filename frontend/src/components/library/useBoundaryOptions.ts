import { ref, shallowRef, watchEffect } from 'vue'
import { errorMessage } from '../../api/http'
import { catalogPage, type BoundaryItem, type CatalogPage } from '../../api/library'

// Edition choices are pinned to the working snapshot, not the optional
// historical snapshot on display in the directory tab.
export function useBoundaryOptions(snapshotId: () => number | null) {
  const editions = shallowRef<BoundaryItem[]>([])
  const problem = ref('')
  const busy = ref(false)
  const refreshCount = ref(0)
  watchEffect((cleanup) => {
    const id = snapshotId()
    void refreshCount.value
    const controller = new AbortController()
    cleanup(() => controller.abort())
    editions.value = []
    problem.value = ''
    busy.value = id !== null
    if (id === null) return

    async function load(snapshot: number) {
      const items: BoundaryItem[] = []
      let page: number | null = 1
      try {
        while (page !== null && !controller.signal.aborted) {
          const chunk: CatalogPage<BoundaryItem> = await catalogPage('boundary', { page, snapshot_id: snapshot }, controller.signal)
          items.push(...chunk.results)
          if (chunk.next !== null && chunk.next <= page) throw new Error('invalid pagination cursor')
          page = chunk.next
        }
        if (!controller.signal.aborted) editions.value = items
      } catch (error) {
        if (!controller.signal.aborted) problem.value = errorMessage(error)
      } finally {
        if (!controller.signal.aborted) busy.value = false
      }
    }
    void load(id)
  })
  return { editions, busy, problem, refresh: () => { refreshCount.value++ } }
}
