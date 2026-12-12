<script setup lang="ts">
import { ref } from 'vue'
import { agentApi } from '../../api/agent'
import { gisRoleLabels, isGISRole } from '../../api/gisRoles'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import { useAssistantExport } from './useAssistantExport'

const page = ref(1)
const { data, loading, problem, reload } = useAnalysisQuery((signal) => agentApi.audit(page.value, signal))
const { busy: exporting, problem: exportProblem, download } = useAssistantExport()
</script>

<template>
  <section class="assistant-panel assistant-audit" aria-label="AI 操作审计" data-testid="assistant-audit">
    <header class="assistant-controls">
      <div><p class="assistant-kicker">04 / LEDGER</p><h3>AI 操作审计</h3></div>
      <button type="button" data-action="refresh-audit" :disabled="loading" @click="reload">刷新审计</button>
      <button type="button" data-action="export-audit" :disabled="exporting || !data?.count" @click="download">导出审计 JSON</button>
    </header>
    <p v-if="exportProblem" class="assistant-warning" role="alert">{{ exportProblem }}</p>
    <p v-if="loading" class="assistant-muted" role="status">正在读取审计记录…</p>
    <p v-else-if="problem" class="assistant-warning" role="alert">{{ problem }}</p>
    <p v-else-if="!data?.results.length" class="assistant-muted">此账号尚无 AI 操作记录。</p>
    <ol v-else class="assistant-audit-list">
      <li v-for="entry in data.results" :key="entry.id" :data-audit-state="entry.state">
        <div><strong>{{ entry.action }}</strong> · {{ entry.layer }}<template v-if="isGISRole(entry.sources.role)"> · {{ gisRoleLabels[entry.sources.role] }}</template> · <code>{{ entry.state }}</code></div>
        <p class="assistant-mono"><time :datetime="entry.created_at">{{ new Date(entry.created_at).toLocaleString('zh-CN', { hour12: false }) }}</time> · {{ entry.elapsed_ms }} ms{{ entry.model ? ` · ${entry.model}` : '' }}</p>
        <p v-if="entry.summary">{{ entry.summary }}</p>
        <details><summary>请求与来源</summary><pre>{{ JSON.stringify({ trace_id: entry.trace_id || undefined, request_id: entry.request_id, thread_id: entry.thread_id, sources: entry.sources }, null, 2) }}</pre></details>
      </li>
    </ol>
    <div v-if="!loading && (page > 1 || data?.next)" class="assistant-controls" aria-label="审计分页">
      <button type="button" :disabled="page <= 1" @click="page--">上一页</button>
      <span>第 {{ page }} 页 / 共 {{ data?.count ?? 0 }} 条</span>
      <button type="button" :disabled="!data?.next" @click="data?.next && (page = data.next)">下一页</button>
    </div>
  </section>
</template>
