<script setup lang="ts">
import { onScopeDispose, ref } from 'vue'
import { requestJson } from '../../api/http'
import type { components } from '../../api/schema'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import UiButton from '../ui/UiButton.vue'
import UiDialog from '../ui/UiDialog.vue'

type Health = components['schemas']['WorkbenchHealth']
const open = ref(false)
const offline = ref(!navigator.onLine)
const syncNetwork = () => { offline.value = !navigator.onLine }
window.addEventListener('online', syncNetwork)
window.addEventListener('offline', syncNetwork)
onScopeDispose(() => {
  window.removeEventListener('online', syncNetwork)
  window.removeEventListener('offline', syncNetwork)
})
const { data, loading, problem, reload } = useAnalysisQuery((signal) =>
  open.value && !offline.value ? requestJson<Health>('/health', { signal }) : null)
const storageLabels: Record<Health['library_storage'], string> = {
  available: '可读取', missing: '目录未创建', unavailable: '无法访问',
}
const workerLabels: Record<Health['worker']['state'], string> = {
  unseen: '尚未收到心跳', recent: '有近期心跳', stale: '心跳过期', unknown: '无法读取心跳',
}
</script>

<template>
  <UiButton data-action="service-status" aria-haspopup="dialog" @click="open = true">服务状态</UiButton>
  <UiDialog v-model="open" title="服务状态">
    <p v-if="offline" role="status">当前离线，无法检查实时服务状态。</p>
    <p v-else-if="loading" role="status">正在检查本地服务…</p>
    <p v-else-if="problem" class="service-warning" role="alert">检查失败：{{ problem }}</p>
    <template v-else-if="data">
      <p role="status">{{ data.ready ? '资料服务可用（分析仍需具备输入）' : '部分服务尚未就绪' }}</p>
      <dl class="service-checks">
        <dt>数据库</dt><dd>{{ data.database_available ? '可读取' : '不可用' }}</dd>
        <dt>资料路径</dt><dd>{{ storageLabels[data.library_storage] }}</dd>
        <dt>目录状态</dt>
        <dd>{{ data.catalog ? `快照 #${data.catalog.snapshot_id} · 修订 ${data.catalog.revision}${data.catalog.empty ? ' · 尚无资料' : ''}` : '无法读取目录头' }}</dd>
        <dt>任务 Worker</dt>
        <dd>{{ workerLabels[data.worker.state] }}<template v-if="data.worker.last_seen_at"> · <time :datetime="data.worker.last_seen_at">{{ new Date(data.worker.last_seen_at).toLocaleString('zh-CN', { hour12: false }) }}</time></template></dd>
        <dt>本地模型</dt><dd>{{ data.local_model_available ? '模型已登记' : '服务不可用或模型未下载' }}</dd>
        <dt>链路 ID</dt><dd><code>{{ data.trace_id }}</code></dd>
      </dl>
      <p class="service-note">心跳只表示近期活动；模型检查只查询本机模型列表，不运行推理。</p>
    </template>
    <UiButton :disabled="offline" :loading="loading" data-action="service-refresh" @click="reload">重新检查</UiButton>
  </UiDialog>
</template>

<style scoped>
.service-checks { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: .45rem .85rem; margin-top: .75rem; padding-block: .65rem; border-block: 1px solid var(--line); }
.service-checks dt, .service-note { color: var(--text-muted); }
.service-checks dd { margin: 0; overflow-wrap: anywhere; }
.service-warning { color: var(--danger); }
</style>
