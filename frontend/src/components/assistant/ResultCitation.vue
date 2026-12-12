<script setup lang="ts">
import { computed, onScopeDispose, shallowRef, ref } from 'vue'
import { useRouter } from 'vue-router'
import { isDigest, type ReplyScope } from '../../api/agent'
import { analysisApi } from '../../api/analysis'
import { gisRoleLabels } from '../../api/gisRoles'
import { errorMessage } from '../../api/http'
import { libraryApi } from '../../api/library'
import type { ResultEvent } from '../../api/streams'
import { selectionQuery, useSelectionStore } from '../../stores/selection'
import { canVerifyOnMap, isEvidenceProof, panelPointers, pinnedTo, verifyCitation, verifyPanel, verifyReport, type InputSource } from './citations'
import AssistantText from './AssistantText.vue'

const props = defineProps<{ result: ResultEvent; scope: ReplyScope }>()
const router = useRouter()
const selectionStore = useSelectionStore()
const citation = shallowRef<Awaited<ReturnType<typeof verifyCitation>> | null>(null)
const report = shallowRef<Awaited<ReturnType<typeof verifyReport>> | null>(null)
const sources = shallowRef<InputSource[] | null>(null)
const panel = computed(() => panelPointers(props.result))
const fact = ref<number | null>(panel.value[0]?.fact_id ?? null)
const busy = ref(false)
const problem = ref('')
const inScope = computed(() => pinnedTo(props.result, props.scope))
const mapCandidate = computed(() => canVerifyOnMap(props.result, props.scope))
const proof = computed(() => isEvidenceProof(props.result, props.scope))
let controller: AbortController | undefined
onScopeDispose(() => controller?.abort())

async function inspect(kind: 'selection' | 'report' | 'panel') {
  if (busy.value) return
  controller = new AbortController()
  const { signal } = controller
  problem.value = ''
  sources.value = null
  busy.value = true
  try {
    if (kind === 'selection') {
      const checked = await verifyCitation(props.result, props.scope, signal)
      if (!signal.aborted) { citation.value = checked; sources.value = checked.evidence.inputs }
    } else if (kind === 'report') {
      const checked = await verifyReport(props.result, props.scope, signal)
      if (!signal.aborted) report.value = checked
    } else {
      const pointer = panel.value.find((item) => item.fact_id === fact.value)
      if (!pointer) return
      const checked = await verifyPanel(props.result, props.scope, pointer, signal)
      if (!signal.aborted) sources.value = checked
    }
  } catch (error) {
    if (!signal.aborted) problem.value = errorMessage(error)
  } finally { if (!signal.aborted) busy.value = false }
}

async function openMap() {
  const checked = citation.value
  if (!checked || !selectionStore.applyRun(checked.run, checked.focus)) return
  await router.push({ path: '/map', query: selectionQuery(selectionStore.state) })
}
</script>

<template>
  <div class="assistant-citation">
    <p class="assistant-mono">
      <strong v-if="result.role">{{ gisRoleLabels[result.role] }} · </strong>快照 #{{ result.snapshotId }}{{ result.runId === null ? '' : ` · 运行 #${result.runId}` }} · {{ result.elapsedMs }} ms
    </p>
    <p v-if="typeof result.sources.method_version === 'string'" class="assistant-muted">方法 {{ result.sources.method_version }}<template v-if="typeof result.sources.boundary_edition_id === 'number'"> · 边界 #{{ result.sources.boundary_edition_id }}</template></p>
    <details><summary>{{ proof ? '已核验的结果行与来源标识' : '工具结果与来源标识' }}</summary><pre>{{ JSON.stringify({ result: result.data, sources: result.sources }, null, 2) }}</pre></details>
    <div v-if="mapCandidate" class="assistant-controls">
      <button type="button" data-action="verify-citation" :disabled="busy || citation !== null" @click="inspect('selection')">核对来源</button>
      <button v-if="citation" type="button" data-action="open-map" class="assistant-primary" @click="openMap">上墙到地图</button>
    </div>
    <p v-else-if="result.selection !== undefined" class="assistant-warning" role="status">地图引文无效或不属于本次提问范围，不能上墙。</p>
    <div v-if="inScope && result.tool === 'read_report' && result.sources.artifact === 'report'" class="assistant-controls">
      <button type="button" data-action="verify-report" :disabled="busy || report !== null" @click="inspect('report')">读取固定运行报告</button>
      <a v-if="report" :href="analysisApi.exportUrl(report.run.run_id, 'report')" download>下载报告</a>
    </div>
    <AssistantText v-if="report" :text="report.text" class="assistant-report" tabindex="0" aria-label="固定运行报告" />
    <div v-if="inScope && panel.length" class="assistant-controls">
      <label>面板事实
        <select v-model="fact" name="panel_fact" :disabled="busy" @change="sources = null">
          <option v-for="row in panel" :key="row.fact_id" :value="row.fact_id">#{{ row.fact_id }} · {{ row.region_code }} · {{ row.year }} · {{ row.indicator_key }}</option>
        </select>
      </label>
      <button type="button" :disabled="busy" @click="inspect('panel')">核对面板来源</button>
    </div>
    <p v-if="busy" class="assistant-muted" role="status">正在读取已登记来源…</p>
    <p v-if="problem" class="assistant-warning" role="alert">{{ problem }}</p>
    <div v-if="sources" data-testid="assistant-citation-sources">
      <p v-if="citation" class="assistant-mono">{{ citation.focus.regionCode ?? '运行范围' }} · {{ citation.focus.year }} · {{ citation.focus.metric }} · {{ citation.evidence.method_version }}</p>
      <p v-if="citation" class="assistant-mono">证据 {{ citation.evidence.evidence_key }}</p>
      <p v-if="!sources.length" class="assistant-muted">该结果没有登记原件。</p>
      <ol v-else>
        <li v-for="(source, index) in sources" :key="index">
          <a v-if="isDigest(source.asset_sha256)" :href="libraryApi.fileHref(source.asset_sha256)" download>下载原件 {{ source.asset_sha256.slice(0, 12) }}…</a>
          <p v-if="source.raw_text">原值 {{ source.raw_text }} {{ source.raw_unit }}</p>
          <p v-if="source.conversion">{{ source.conversion }} {{ source.rule_version }}</p>
          <pre>{{ JSON.stringify(source.location, null, 2) }}</pre>
        </li>
      </ol>
    </div>
  </div>
</template>
