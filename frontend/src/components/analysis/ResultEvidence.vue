<script setup lang="ts">
import { ref } from 'vue'
import { analysisApi } from '../../api/analysis'
import { apiUrl } from '../../api/http'
import { useAnalysisQuery } from './useAnalysisQuery'

const props = defineProps<{ runId: number; evidenceKey: string }>()
const open = ref(false)
const { data, loading, problem, reload } = useAnalysisQuery((signal) => open.value
  ? analysisApi.evidence(props.runId, props.evidenceKey, signal) : null)
function sourceUrl(hash: string) {
  return /^[a-f\d]{64}$/.test(hash) ? apiUrl(`/library/assets/${hash}/download`).href : undefined
}
</script>

<template>
  <div class="evidence-action">
    <button type="button" data-action="show-evidence" :aria-expanded="open" @click="open = !open">{{ open ? '关闭来源证据' : '查看来源证据' }}</button>
    <div v-if="open" role="region" aria-label="来源证据">
      <p v-if="loading" role="status">正在读取固定运行的来源证据…</p>
      <p v-else-if="problem" role="alert" class="research-warning">{{ problem }} <button type="button" @click="reload">重试</button></p>
      <template v-else-if="data">
        <p class="research-ident">运行 #{{ data.run_id }} · 快照 #{{ data.snapshot_id }} · {{ data.method_version }}</p>
        <ul v-if="data.inputs.length" class="sources">
          <li v-for="(input, index) in data.inputs" :key="`${input.asset_sha256}:${index}`">
            <a v-if="sourceUrl(input.asset_sha256)" :href="sourceUrl(input.asset_sha256)" download>下载来源原件 {{ index + 1 }}</a>
            <p class="research-ident">SHA-256 {{ input.asset_sha256 }} · 快照 #{{ input.source_snapshot }}</p>
            <pre>{{ JSON.stringify({ 位置: input.location, 原值: input.raw_text, 原单位: input.raw_unit, 转换: input.conversion, 规则: input.rule_version }, null, 2) }}</pre>
          </li>
        </ul>
        <p v-else class="research-muted">该证据没有单列原件；请核对口径与上游运行。</p>
        <ul v-if="data.links.length" class="sources">
          <li v-for="link in data.links" :key="`${link.run_id}:${link.evidence_key}`">
            <RouterLink :to="{ path: '/analysis', query: { run_id: String(link.run_id) } }">查看上游运行 #{{ link.run_id }}</RouterLink>
            <span class="research-ident"> · {{ link.role }}</span>
          </li>
        </ul>
        <details open><summary>证据详情</summary><pre tabindex="0">{{ JSON.stringify(data.details, null, 2) }}</pre></details>
      </template>
    </div>
  </div>
</template>

<style scoped>
.evidence-action { margin-top: .8rem; }
.sources { padding-inline-start: 1.15rem; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; max-height: 13rem; overflow: auto; background: var(--surface-field); padding: .45rem; }
summary { cursor: pointer; }
</style>
