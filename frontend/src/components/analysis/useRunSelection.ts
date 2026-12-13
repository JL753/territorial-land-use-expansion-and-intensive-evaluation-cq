import { computed, onScopeDispose, ref, shallowRef, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { analysisApi, type Run } from '../../api/analysis'
import { errorMessage, onSessionEnded } from '../../api/http'
import { useCatalogHeadStore } from '../../stores/catalogHead'
import { focusKeys, selectionFromQuery, selectionQuery, useSelectionStore, type SelectionFocus } from '../../stores/selection'

function useRunDetail(runId: Ref<number | null>) {
  const catalog = useCatalogHeadStore()
  const detail = shallowRef<Run | null>(null)
  const loading = ref(false)
  const problem = ref('')
  const revision = ref(0)
  const stop = watch([runId, revision, () => catalog.head?.revision], ([id], previous, onCleanup) => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    onCleanup(() => { controller.abort(); clearTimeout(timer) })
    if (previous?.[0] !== id) detail.value = null
    problem.value = ''
    loading.value = id !== null
    if (id === null) return
    const read = async () => {
      try {
        const run = await analysisApi.run(id, controller.signal)
        if (controller.signal.aborted) return
        detail.value = run
        if (run.status === 'queued' || run.status === 'running') timer = setTimeout(read, 1800)
      } catch (error) {
        if (!controller.signal.aborted) problem.value = errorMessage(error)
      } finally {
        if (!controller.signal.aborted) loading.value = false
      }
    }
    void read()
  }, { immediate: true })
  onScopeDispose(onSessionEnded(() => {
    stop()
    detail.value = null
    loading.value = false
    problem.value = ''
  }))
  return { detail, loading, problem, refresh: () => { revision.value++ } }
}

export function useRunSelection(fallback?: Ref<number | null>) {
  const route = useRoute()
  const router = useRouter()
  const selection = useSelectionStore()
  const originPath = route.path
  const fromRoute = computed(() => selectionFromQuery(route.query))
  const idInvalid = computed(() => Object.hasOwn(route.query, 'run_id') && fromRoute.value.runId === null)
  const runId = computed(() => idInvalid.value ? null : fromRoute.value.runId ?? selection.runId ?? fallback?.value ?? null)
  const { detail, loading, problem, refresh } = useRunDetail(runId)
  const linkProblem = computed(() => {
    if (idInvalid.value) return '运行链接无效。'
    if (detail.value && fromRoute.value.runId && Object.hasOwn(route.query, 'snapshot_id')
      && fromRoute.value.snapshotId !== detail.value.snapshot_id) return '链接中的资料快照与运行不匹配。'
    return ''
  })
  const run = computed(() => !linkProblem.value && detail.value?.run_id === runId.value ? detail.value : null)
  const result = computed(() => run.value?.status === 'succeeded' ? run.value : null)

  function syncQuery() {
    if (route.path !== originPath) return Promise.resolve()
    const canonical = selectionQuery(selection.state)
    if (focusKeys.every((key) => canonical[key] === route.query[key])) return Promise.resolve()
    return router.replace({ query: { ...route.query, ...canonical }, hash: route.hash })
  }

  watch([result, () => route.query], ([ready]) => {
    if (!ready || route.path !== originPath) return
    const queryFocus = fromRoute.value
    const focus: Partial<SelectionFocus> = {}
    if (Object.hasOwn(route.query, 'region_code')) focus.regionCode = queryFocus.regionCode
    if (Object.hasOwn(route.query, 'year')) focus.year = queryFocus.year
    if (Object.hasOwn(route.query, 'metric')) focus.metric = queryFocus.metric
    if (queryFocus.runId) {
      focus.regionCode = queryFocus.regionCode
      focus.year = queryFocus.year
      focus.metric = queryFocus.metric
    }
    selection.applyRun(ready, focus)
    // The overview auto-selects the latest successful run for its preview. Do not
    // rewrite the home URL just because that background request completed: a
    // pending replace can race with a user's navigation to another workspace page.
    // Explicit map/table selections still synchronize through pick().
    if (originPath !== '/') void syncQuery()
  }, { immediate: true })

  function pick(focus: Partial<SelectionFocus>) {
    if (result.value && selection.applyRun(result.value, focus)) void syncQuery()
  }

  async function openRun(id: number) {
    await router.replace({ query: { ...route.query, ...selectionQuery({ snapshotId: null, runId: id,
      regionCode: null, year: null, metric: null }) }, hash: route.hash })
  }

  return { selection, run, result, runId, loading, problem, linkProblem, pick, openRun, refresh }
}
