import { computed, onScopeDispose, ref, watch } from 'vue'
import { agentApi } from '../../api/agent'
import { errorMessage, onSessionEnded } from '../../api/http'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'

const PAGE_SIZE = 50 // apps/agent/views.py uses this for message history.

export function useAssistantThreads() {
  const selected = ref<string | null>(null)
  const threadPage = ref(1)
  const historyPage = ref(1)
  const title = ref('')
  const createdTitle = ref('')
  const creating = ref(false)
  const createProblem = ref('')
  let createRequest: AbortController | undefined

  const threads = useAnalysisQuery((signal) => agentApi.threads(threadPage.value, signal))
  const messages = useAnalysisQuery((signal) => selected.value ? agentApi.messages(selected.value, historyPage.value, signal) : null)
  watch(threads.data, (page) => {
    if (page && selected.value === null) select(page.results[0]?.id ?? null)
  })

  function reset() {
    createRequest?.abort()
    selected.value = null
    createdTitle.value = ''
    title.value = ''
  }
  onScopeDispose(reset)
  onScopeDispose(onSessionEnded(reset))

  const currentTitle = computed(() => createdTitle.value || '当前会话')
  const latest = computed(() => Math.max(1, Math.ceil((messages.data.value?.count ?? 0) / PAGE_SIZE)))

  function select(id: string | null) {
    if (selected.value === id) return
    createdTitle.value = threads.data.value?.results.find((thread) => thread.id === id)?.title ?? ''
    historyPage.value = 1
    selected.value = id
  }
  async function create() {
    if (creating.value || [...title.value].length > 120) return
    const controller = new AbortController()
    createRequest = controller
    creating.value = true
    createProblem.value = ''
    try {
      const thread = await agentApi.createThread(title.value, controller.signal)
      if (controller.signal.aborted) return
      select(thread.id)
      createdTitle.value = thread.title
      title.value = ''
      threadPage.value = 1
      threads.reload()
    } catch (error) {
      if (!controller.signal.aborted) createProblem.value = errorMessage(error)
    } finally {
      if (!controller.signal.aborted) creating.value = false
    }
  }

  return { selected, title, creating, createProblem, threadPage, historyPage, threads, messages, currentTitle, latest, select, create }
}
