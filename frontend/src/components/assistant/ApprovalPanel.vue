<script setup lang="ts">
import { onScopeDispose, ref, watch } from 'vue'
import { managementActions, type Approval, type Decision } from '../../api/agent'
import type { ApprovalState } from './useAssistantApprovals'

const props = defineProps<{ approval: Approval; state?: ApprovalState }>()
const emit = defineEmits<{ decide: [approval: Approval, decision: Decision] }>()
const expired = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined
watch(() => props.approval.expires_at, (expiry) => {
  clearTimeout(timer)
  const time = Date.parse(expiry)
  const delay = time - Date.now()
  expired.value = delay <= 0
  if (delay > 0) timer = setTimeout(() => { expired.value = true }, Math.min(delay, 0x7fffffff))
}, { immediate: true })
onScopeDispose(() => clearTimeout(timer))
</script>

<template>
  <section class="assistant-approval" data-testid="assistant-approval" :data-state="state?.status ?? (expired ? 'expired' : 'pending')" aria-label="管理动作确认">
    <h4>{{ managementActions[approval.action] }}</h4>
    <p>{{ approval.summary }}</p>
    <p class="assistant-mono">基准目录修订 {{ approval.base_revision }} · 截止 <time :datetime="approval.expires_at">{{ new Date(approval.expires_at).toLocaleString('zh-CN', { hour12: false }) }}</time></p>
    <details><summary>固定参数</summary><pre>{{ JSON.stringify(approval.parameters, null, 2) }}</pre></details>
    <p v-if="state?.status === 'failed'" class="assistant-warning" role="alert">{{ state.message }}</p>
    <p v-else-if="state?.status === 'submitting'" role="status">正在提交一次性决定…</p>
    <p v-else-if="state?.status === 'rejected'" role="status">已拒绝，未执行此操作。</p>
    <div v-else-if="state?.status === 'accepted'" role="status" data-testid="assistant-approval-effect">
      <p>已批准。</p>
      <p v-if="state.effect?.snapshot_id">当前快照 #{{ state.effect.snapshot_id }} · 目录修订 {{ state.effect.revision }}</p>
      <p v-if="state.effect?.batch_id">已提交资料批次 #{{ state.effect.batch_id }}，不代表已导入；<RouterLink to="/data">到资料页查看任务</RouterLink>。</p>
      <p v-if="state.effect?.job_id" class="assistant-mono">任务 {{ state.effect.job_id }}</p>
    </div>
    <p v-else-if="expired" class="assistant-warning" role="status">确认已过期，未执行。需要重新提议。</p>
    <template v-else>
      <p class="assistant-muted">默认不执行。此决定限原登录会话使用一次，服务器按当前版本复核。</p>
      <div class="assistant-controls">
        <button type="button" data-decision="reject" @click="emit('decide', approval, 'reject')">拒绝</button>
        <button class="assistant-review" type="button" data-decision="approve" @click="emit('decide', approval, 'approve')">批准执行</button>
      </div>
    </template>
  </section>
</template>
