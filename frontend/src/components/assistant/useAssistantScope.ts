import { computed, ref, shallowRef, watch } from 'vue'
import { analysisApi, type Run } from '../../api/analysis'
import { agentApi, isId } from '../../api/agent'
import { libraryApi, type Version } from '../../api/library'
import { useCatalogHeadStore } from '../../stores/catalogHead'
import { useSelectionStore } from '../../stores/selection'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'

function mergeBy<T>(current: T[], updates: T[], key: (item: T) => number): T[] {
  return [...new Map([...current, ...updates].map((item) => [key(item), item])).values()]
}

export function useAssistantScope() {
  const selection = useSelectionStore()
  const catalog = useCatalogHeadStore()
  const initialRun = selection.runId
  const snapshot = ref(selection.snapshotId ?? catalog.head?.snapshot_id ?? null)
  const run = ref<number | null>(null)
  const versionPage = ref(1)
  const runPage = ref(1)
  const versions = shallowRef<Version[]>([])
  const runs = shallowRef<Run[]>([])
  const service = useAnalysisQuery(agentApi.status)
  const versionQuery = useAnalysisQuery((signal) => libraryApi.versions(versionPage.value, signal))
  const runsQuery = useAnalysisQuery((signal) => snapshot.value === null ? null
    : analysisApi.list({ snapshot_id: snapshot.value, page: runPage.value }, signal))
  const initialDetail = useAnalysisQuery((signal) => initialRun === null ? null : analysisApi.run(initialRun, signal))
  const current = computed(() => catalog.head ?? versionQuery.data.value)

  watch(versionQuery.data, (page) => {
    if (!page) return
    versions.value = mergeBy(versions.value, page.results, (row) => row.snapshot_id)
    if (snapshot.value === null && isId(page.snapshot_id)) snapshot.value = page.snapshot_id
  })
  watch(snapshot, () => { run.value = null; runs.value = []; runPage.value = 1 }, { flush: 'sync' })
  watch(runsQuery.data, (page) => {
    if (!page) return
    const eligible = page.results.filter((row) => row.snapshot_id === snapshot.value && row.status === 'succeeded')
    runs.value = mergeBy(runs.value, eligible, (row) => row.run_id)
  })
  watch(initialDetail.data, (detail) => {
    if (detail?.run_id === initialRun && detail?.status === 'succeeded' && detail.snapshot_id === snapshot.value && run.value === null) {
      run.value = detail.run_id
    }
  })

  const runOptions = computed(() => {
    const initial = initialDetail.data.value
    return initial?.status === 'succeeded' && initial.snapshot_id === snapshot.value
      ? mergeBy([initial], runs.value, (row) => row.run_id) : runs.value
  })
  const pinnedRun = computed(() => runOptions.value.find((entry) => entry.run_id === run.value) ?? null)
  const snapshotOptions = computed(() => {
    const values = new Map(versions.value.map((entry) => [entry.snapshot_id, entry.summary]))
    for (const id of [current.value?.snapshot_id, snapshot.value]) if (isId(id) && !values.has(id)) values.set(id, '')
    return [...values].map(([id, summary]) => ({ id, summary })).sort((a, b) => b.id - a.id)
  })
  const refresh = () => {
    service.reload()
    versionQuery.reload()
    runsQuery.reload()
    if (initialDetail.problem.value) initialDetail.reload()
  }

  return { snapshot, run, current, service, refresh, pinnedRun, snapshotOptions, runOptions,
    moreVersions: () => { const next = versionQuery.data.value?.next; if (isId(next)) versionPage.value = next },
    moreRuns: () => { const next = runsQuery.data.value?.next; if (isId(next)) runPage.value = next },
    hasMoreVersions: computed(() => isId(versionQuery.data.value?.next)),
    hasMoreRuns: computed(() => isId(runsQuery.data.value?.next)),
    scopeProblem: computed(() => versionQuery.problem.value || runsQuery.problem.value || initialDetail.problem.value),
    scopeBusy: computed(() => versionQuery.loading.value || runsQuery.loading.value || initialDetail.loading.value),
    reloadVersions: versionQuery.reload,
  }
}
