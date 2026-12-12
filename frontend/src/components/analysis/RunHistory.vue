<script setup lang="ts">
import { ref, watch } from 'vue'
import { analysisApi, type RunKind, type RunStatus } from '../../api/analysis'
import { useAnalysisQuery } from './useAnalysisQuery'

const props = defineProps<{ snapshot?: number; selected: number | null; revision: number }>()
defineEmits<{ open: [id: number] }>()
const page = ref(1), kind = ref<RunKind | ''>(''), currentOnly = ref(false), status = ref<RunStatus | ''>('')
watch([kind, currentOnly, status, () => props.snapshot, () => props.revision], () => { page.value = 1 }, { flush: 'sync' })
const { data, loading, problem, reload } = useAnalysisQuery((signal) => {
  void props.revision
  return analysisApi.list({ page: page.value, snapshot_id: currentOnly.value ? props.snapshot : undefined,
    kind: kind.value || undefined, status: status.value || undefined }, signal)
})
const statusText = { queued: '排队', running: '进行中', succeeded: '已发布', failed: '失败' }
</script>

<template>
  <section class="research-panel run-history" aria-labelledby="history-heading">
    <p class="research-kicker">REGISTRY</p><h3 id="history-heading">运行历史</h3>
    <div class="research-actions">
      <label>模板 <select v-model="kind"><option value="">全部</option><option value="expansion">扩张</option><option value="intensive">集约</option><option value="association">关联</option></select></label>
      <label>状态 <select v-model="status" name="run-status"><option value="">全部状态</option><option v-for="(label, value) in statusText" :key="value" :value="value">{{ label }}</option></select></label>
      <label class="research-check"><input v-model="currentOnly" type="checkbox" :disabled="!snapshot"> 仅所选资料快照</label>
    </div>
    <p v-if="loading" role="status">正在读取运行历史…</p>
    <p v-else-if="problem" class="research-warning" role="alert">{{ problem }} <button type="button" @click="reload">重试</button></p>
    <p v-else-if="!data?.results.length">没有符合条件的运行。</p>
    <ul v-else aria-label="运行列表">
      <li v-for="run in data.results" :key="run.run_id">
        <button type="button" :aria-pressed="selected === run.run_id" :data-run="run.run_id" @click="$emit('open', run.run_id)">
          <span>{{ run.title }}</span><small>{{ statusText[run.status] }} · #{{ run.run_id }} · 快照 #{{ run.snapshot_id }}</small>
        </button>
      </li>
    </ul>
    <div v-if="data && (page > 1 || data.next)" class="research-actions">
      <button type="button" :disabled="page <= 1" @click="page--">上页</button><span>第 {{ page }} 页</span>
      <button type="button" :disabled="!data.next" @click="page++">下页</button>
    </div>
  </section>
</template>

<style scoped>
ul { list-style: none; margin: 0; padding: 0; display: grid; gap: .35rem; max-height: 27rem; overflow: auto; }
li button { width: 100%; display: grid; justify-items: start; text-align: start; gap: .28rem; }
li button[aria-pressed="true"] { border-color: var(--brand-500); background: var(--surface-selected); font-weight: 650; }
small { color: var(--text-muted); }
</style>
