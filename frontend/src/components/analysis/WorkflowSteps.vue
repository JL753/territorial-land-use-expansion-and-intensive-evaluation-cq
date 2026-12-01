<script setup lang="ts">
import { computed } from 'vue'
import type { RunStage, RunStatus } from '../../api/analysis'

const props = defineProps<{ status: RunStatus; active: RunStage | null; completed: number; total: number | null; error?: string }>()
const stages = [
  { key: 'check_inputs', label: '校验输入' }, { key: 'compute', label: '计算' }, { key: 'publish', label: '发布成果' },
] as const
const text = { pending: '未开始', running: '进行中', done: '已完成', failed: '失败' }
const steps = computed(() => {
  const current = stages.findIndex((step) => step.key === props.active)
  return stages.map((step, index) => ({ ...step, state: props.status === 'succeeded' ? 'done'
    : props.status === 'queued' || index > current ? 'pending'
      : index < current ? 'done' : props.status === 'failed' ? 'failed' : 'running' } as const))
})
</script>

<template>
  <section aria-label="运行进度" aria-live="polite">
    <ol class="steps">
      <li v-for="(step, index) in steps" :key="step.key" :data-stage="step.key" :data-state="step.state">
        <span class="step-number" aria-hidden="true">0{{ index + 1 }}</span>
        <strong>{{ step.label }}</strong><small>{{ text[step.state] }}</small>
      </li>
    </ol>
    <p v-if="status === 'queued'">已进入工作队列，等待后台处理。</p>
    <p v-if="status === 'running' && total && total > 0">
      <progress :value="completed" :max="total" aria-label="已处理项" /> {{ completed }} / {{ total }}
    </p>
    <p v-if="status === 'failed'" class="research-warning" role="alert">{{ error || '任务未完成，请核对输入后重试。' }}</p>
  </section>
</template>

<style scoped>
.steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .6rem; padding: 0; list-style: none; }
li { display: grid; gap: .25rem; padding: .7rem; border-top: 2px solid #436070; background: #111f2c; }
li[data-state="running"], li[data-state="done"] { border-color: #64ceda; }
li[data-state="failed"] { border-color: #ffc275; color: #ffcd8b; }
.step-number { font: .7rem Consolas, monospace; color: #9db7c6; }
small { color: #adbfcd; }
progress { max-width: 60%; accent-color: #69d7e6; }
</style>
