<script setup lang="ts">
import { computed, ref, shallowRef, watchEffect } from 'vue'
import { ApiError, errorMessage } from '../../api/http'
import { libraryApi, type Batch, type Job } from '../../api/library'

const props = defineProps<{ batchId: number }>()
const emit = defineEmits<{ settled: [] }>()
const batch = shallowRef<Batch>()
const job = shallowRef<Job>()
const problem = ref('')
const paused = ref(false)
const retrying = ref(false)
const polling = ref(0)
const statusLabels: Record<Batch['status'], string> = { queued: '排队', running: '执行中', succeeded: '处理完成', failed: '失败', rejected: '已拒绝' }
const stageLabels: Record<string, string> = { check_inputs: '校验', parse: '识别与校验', publish: '归并与发布', parse_failed: '解析未通过', done: '已结束' }
function isTerminal(record: Batch | undefined) {
  return record !== undefined && ['succeeded', 'failed', 'rejected'].includes(record.status)
}
const terminal = computed(() => isTerminal(batch.value))
const retryLifetime = shallowRef<AbortController>()

watchEffect((cleanup) => {
  const batchId = props.batchId
  void polling.value
  const controller = new AbortController()
  retryLifetime.value = controller
  let timer: ReturnType<typeof setTimeout> | undefined
  let ticks = 0
  batch.value = undefined; job.value = undefined; problem.value = ''; paused.value = false
  cleanup(() => { controller.abort(); if (timer !== undefined) clearTimeout(timer) })

  async function update() {
    try {
      const record = await libraryApi.batch(batchId, controller.signal)
      if (controller.signal.aborted) return
      batch.value = record
      if (record.job_id) {
        try {
          const status = await libraryApi.job(record.job_id, controller.signal)
          if (!controller.signal.aborted) job.value = status
        } catch (error) {
          if (!(error instanceof ApiError && error.status === 403)) throw error
        }
      }
      if (controller.signal.aborted) return
      if (isTerminal(record)) emit('settled')
      else if (++ticks < 300) timer = setTimeout(() => { void update() }, 1400)
      else paused.value = true
    } catch (error) {
      if (!controller.signal.aborted) problem.value = errorMessage(error)
    }
  }
  void update()
})

async function retry() {
  if (retrying.value || !retryLifetime.value) return
  const signal = retryLifetime.value.signal
  retrying.value = true; problem.value = ''
  try {
    await libraryApi.retry(props.batchId, signal)
    if (!signal.aborted) polling.value++
  } catch (error) {
    if (!signal.aborted) problem.value = errorMessage(error)
  } finally { retrying.value = false }
}
</script>

<template>
  <article class="asset-card" aria-labelledby="batch-title">
    <h3 id="batch-title">导入批次 #{{ batchId }}</h3>
    <p v-if="problem" role="alert" class="library-warning">{{ problem }}</p>
    <p v-if="!batch && !problem" role="status">正在读取任务…</p>
    <template v-if="batch">
      <div class="library-actions"><span role="status" class="library-tag">{{ statusLabels[batch.status] }}</span>
        <span v-if="job?.stage">{{ stageLabels[job.stage] ?? job.stage }}</span>
        <progress v-if="!terminal && job?.total && job.total > 0" :value="job.completed" :max="job.total" aria-label="处理任务进度" />
        <span v-if="batch.result_snapshot_id !== null">结果快照 #{{ batch.result_snapshot_id }}</span>
      </div>
      <p v-if="batch.summary.outcome === 'unchanged'">当前快照已含同一作用；没有生成空版本。</p>
      <p v-if="batch.summary.outcome === 'review_required'">有资料待核对，没有发布新的可用选值。</p>
      <p v-if="job?.error?.message" class="library-warning">{{ job.error.message }}</p>
      <p v-if="terminal" class="muted">发现竞值 {{ batch.summary.conflicts ?? 0 }} 项 · 待补充声明 {{ batch.summary.pending ?? 0 }} 项</p>
      <details v-if="batch.issues.pending?.length || batch.issues.issues?.length">
        <summary>待核对原文位置和诊断</summary>
        <ol><li v-for="(issue, index) in [...(batch.issues.pending ?? []), ...(batch.issues.issues ?? [])].slice(0, 80)" :key="index">
          {{ issue.reason ?? issue.message ?? issue.code }}
          <details v-if="issue.detail"><summary>依据</summary><pre>{{ JSON.stringify(issue.detail, null, 2) }}</pre></details>
        </li></ol><p class="muted">最多显示 80 条。可打开已归档上传修订声明，重新提交批次。</p>
      </details>
      <details v-if="batch.can_reopen && batch.upload_ids.length"><summary>本批上传编号</summary><ul><li v-for="id in batch.upload_ids" :key="id"><code>{{ id }}</code></li></ul></details>
    </template>
    <p v-if="paused" class="muted">已暂停浏览器轮询，后台继续处理。</p>
    <div class="library-actions">
      <button v-if="problem || paused" type="button" @click="polling++">重新读取状态</button>
      <button v-if="batch?.can_retry" type="button" :disabled="retrying" @click="retry">从检查点重试</button>
      <p v-else-if="batch?.status === 'failed' && batch.can_reopen" class="muted">此任务不能按原输入重试；请用已归档原件发新请求。</p>
    </div>
  </article>
</template>
