<script setup lang="ts">
import ResearchTools from '../components/atlas/ResearchTools.vue'
import { computed, ref, watch } from 'vue'
import { analysisApi, type ReplacementRuns, type RunKind, type RunParameterSet, type Scheme, type StartRun } from '../api/analysis'
import { errorMessage } from '../api/http'
import { useCatalogHeadStore } from '../stores/catalogHead'
import { useToastStore } from '../stores/toasts'
import { useAnalysisQuery } from '../components/analysis/useAnalysisQuery'
import { useRunSelection } from '../components/analysis/useRunSelection'
import { useRunMutation } from '../components/analysis/useRunMutation'
import TemplateCards from '../components/analysis/TemplateCards.vue'
import RunParameters from '../components/analysis/RunParameters.vue'
import SnapshotPicker from '../components/analysis/SnapshotPicker.vue'
import RunHistory from '../components/analysis/RunHistory.vue'
import WorkflowSteps from '../components/analysis/WorkflowSteps.vue'
import RerunPanel from '../components/analysis/RerunPanel.vue'
import RunResult from '../components/analysis/RunResult.vue'
import ResultCharts from '../components/analysis/ResultCharts.vue'
import PageHeading from '../components/ui/PageHeading.vue'
import '../components/analysis/research.css'

const catalog = useCatalogHeadStore()
const toasts = useToastStore()
const pinnedSnapshot = ref<number | null>(null)
const activeSnapshot = computed(() => catalog.head?.snapshot_id)
const snapshotId = computed(() => pinnedSnapshot.value ?? activeSnapshot.value)
const kind = ref<RunKind>('expansion')
const { data: templates, loading: templatesLoading, problem: templateProblem, reload: reloadTemplates } = useAnalysisQuery(analysisApi.templates)
const { data: availability, loading: availabilityLoading, problem: availabilityProblem, reload: reloadAvailability } = useAnalysisQuery((signal) =>
  snapshotId.value ? analysisApi.availability(snapshotId.value, signal) : null)
const { selection, run, result, runId, loading, problem, linkProblem, pick, openRun, refresh } = useRunSelection()
const { busy, error: submitProblem, revision, submit, signal } = useRunMutation(openRun)
const flag = computed(() => availability.value?.snapshot_id === snapshotId.value ? availability.value?.templates.find((item) => item.kind === kind.value) : undefined)
const runnable = computed(() => !!flag.value?.available && !!templates.value?.results.find((item) => item.kind === kind.value)?.method_available)
const scheme = ref<Scheme | null>(null), schemePage = ref(1), saving = ref(false), savedMessage = ref(''), savedError = ref('')
const { data: schemes, problem: schemesProblem, reload: reloadSchemes } = useAnalysisQuery((requestSignal) => analysisApi.schemes(schemePage.value, requestSignal))
const historyRevision = ref(0)
watch(() => [run.value?.run_id, run.value?.status] as const, ([id, status], [previousId, previous]) => {
  if (id && id === previousId && status === 'failed' && (previous === 'running' || previous === 'queued')) {
    toasts.notify(`运行 #${id} 未完成，请查看任务诊断。`, 'warning')
  }
})
watch([() => run.value?.status, revision], ([status]) => {
  historyRevision.value++
  if (status === 'succeeded' && run.value?.snapshot_id === snapshotId.value) reloadAvailability()
})

function setKind(value: RunKind) { kind.value = value; scheme.value = null }
function applyScheme(value: string) {
  scheme.value = schemes.value?.results.find((item) => String(item.id) === value) ?? null
  if (scheme.value) kind.value = scheme.value.kind
}
function start(parameters: RunParameterSet) {
  if (!snapshotId.value || !runnable.value) return
  const body: StartRun = { snapshot_id: snapshotId.value, kind: kind.value, parameters }
  void submit(body, (key, controller) => analysisApi.start(body, key, controller))
}
function rerun(snapshot: number, replacement: ReplacementRuns) {
  const id = run.value?.run_id
  if (id) void submit({ id, snapshot, replacement }, (key, controller) => analysisApi.rerun(id, snapshot, replacement, key, controller))
}
async function save(name: string, parameters: RunParameterSet) {
  if (saving.value || busy.value) return
  saving.value = true; savedMessage.value = ''; savedError.value = ''
  try {
    const saved = await analysisApi.saveScheme({ name, kind: kind.value, parameters }, signal)
    if (signal.aborted) return
    savedMessage.value = `方案「${saved.name}」已保存为 v${saved.version}。`
    schemePage.value = 1
    reloadSchemes()
  } catch (error) {
    if (!signal.aborted) savedError.value = errorMessage(error)
  } finally { saving.value = false }
}
</script>

<template>
  <div class="analysis-room research-ui">
    <PageHeading kicker="ANALYSIS LAB / 02" title="分析实验室" description="选择研究模板，固定资料输入，核对真正发布的县域成果。" />
    <div class="room-grid">
      <section class="research-panel" aria-labelledby="parameters-heading">
        <h3 id="parameters-heading">研究方案 <small v-if="snapshotId" class="research-ident">资料快照 #{{ snapshotId }}</small></h3>
        <SnapshotPicker v-model="pinnedSnapshot" :active="activeSnapshot" />
        <p v-if="catalog.problem && !activeSnapshot" class="research-warning" role="alert">{{ catalog.problem }} <button type="button" @click="catalog.refresh">重读目录</button></p>
        <p v-if="templatesLoading || availabilityLoading" role="status">正在核对模板及输入…</p>
        <p v-if="templateProblem" class="research-warning" role="alert">{{ templateProblem }} <button type="button" @click="reloadTemplates">重试</button></p>
        <p v-if="availabilityProblem" class="research-warning" role="alert">{{ availabilityProblem }} <button type="button" @click="reloadAvailability">重试</button></p>
        <div class="analysis-readiness" :data-ready="runnable">
          <strong>{{ templatesLoading || availabilityLoading ? '正在核对输入' : runnable ? '模板及输入已就绪' : '当前尚不能启动此模板' }}</strong>
          <span v-if="snapshotId">快照 #{{ snapshotId }}</span>
          <span v-if="availability && availability.snapshot_id === snapshotId">边界 {{ availability.boundary_editions.length }} · 栅格产品 {{ availability.raster_products.length }} · 面板期次 {{ availability.panel_years.length }}</span>
          <RouterLink :to="{ path: '/data', query: { section: 'catalog' } }">核对资料目录</RouterLink>
        </div>
        <TemplateCards :templates="templates?.results ?? []" :availability="availability" :selected="kind" @select="setKind" />
        <div class="research-actions">
          <label>载入已存方案 <select :value="scheme?.id ?? ''" @change="applyScheme(($event.target as HTMLSelectElement).value)">
            <option value="">使用空白方案</option>
            <option v-for="item in schemes?.results ?? []" :key="item.id" :value="item.id">{{ item.name }} · v{{ item.version }}</option>
          </select></label>
          <button v-if="schemePage > 1" type="button" @click="schemePage--">上页方案</button>
          <button v-if="schemes?.next" type="button" @click="schemePage++">下页方案</button>
          <span v-if="schemesProblem" class="research-warning">{{ schemesProblem }} <button type="button" @click="reloadSchemes">重试</button></span>
        </div>
        <ul v-if="flag?.reasons.length" class="research-warning"><li v-for="reason in flag.reasons" :key="reason">{{ reason }}</li></ul>
        <RunParameters :key="kind" :kind="kind" :availability="availability" :blocked="!runnable" :submitting="busy || saving" :scheme="scheme" @run="start" @save="save" />
        <p v-if="submitProblem || savedError" class="research-warning" role="alert">{{ submitProblem || savedError }}</p>
        <p v-if="savedMessage" role="status">{{ savedMessage }}</p>
      </section>
      <RunHistory :snapshot="snapshotId" :selected="runId" :revision="historyRevision" @open="openRun" />
    </div>
    <p v-if="loading && !run" role="status">正在读取已选运行…</p>
    <p v-if="linkProblem || problem" class="research-warning" role="alert">{{ linkProblem || problem }} <button v-if="problem" type="button" @click="refresh">重试</button></p>
    <section v-if="run" class="research-panel" aria-labelledby="run-heading">
      <h3 id="run-heading">{{ run.title }}</h3>
      <p class="research-ident">运行 #{{ run.run_id }} · 快照 #{{ run.snapshot_id }} · {{ run.method_version }}</p>
      <WorkflowSteps :status="run.status" :active="run.stage || null" :completed="run.completed" :total="run.total" :error="run.error?.message" />
      <RerunPanel v-if="result || run.status === 'failed'" :key="run.run_id" :run="run" :active-snapshot="activeSnapshot" :busy="busy" @rerun="rerun" />
      <p v-if="submitProblem" class="research-warning" role="status">{{ submitProblem }}</p>
      <ResearchTools v-if="result" :run="result" :key="'alerts-'+result.run_id" mode="analysis" />
      <RunResult v-if="result" :key="result.run_id" :run="result" :focus="selection.state" @pick="pick" />
      <ResultCharts v-if="result" :key="`charts-${result.run_id}`" :run="result" :focus="selection.state" @pick="pick" />
    </section>
  </div>
</template>

<style scoped>
.analysis-room { max-width: 90rem; margin: 0 auto; display: grid; gap: .9rem; }
:deep(.run-form) { margin-top: .95rem; }
.room-grid { display: grid; grid-template-columns: minmax(0, 2.5fr) minmax(14rem, 1fr); gap: .9rem; }
@media (max-width: 55rem) { .room-grid { grid-template-columns: minmax(0, 1fr); } }
.analysis-readiness { display: flex; align-items: baseline; flex-wrap: wrap; gap: .4rem .8rem; border: 1px solid var(--line); border-inline-start: 3px solid var(--line-strong); border-radius: var(--radius-sm); padding: .65rem; margin-block: .75rem; background: var(--surface-field); font-size: .82rem; color: var(--text-muted); }
.analysis-readiness strong { color: var(--text-heading); }
.analysis-readiness[data-ready='true'] { border-inline-start-color: var(--positive); }
</style>
