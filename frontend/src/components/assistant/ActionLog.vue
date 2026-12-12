<script setup lang="ts">
import type { Approval, Decision } from '../../api/agent'
import { gisRoleLabels } from '../../api/gisRoles'
import type { ApprovalState } from './useAssistantApprovals'
import type { ReplyView } from './useAssistantReply'
import ApprovalPanel from './ApprovalPanel.vue'
import ResultCitation from './ResultCitation.vue'

defineProps<{ active: ReplyView | null; approvals: Record<string, ApprovalState> }>()
const emit = defineEmits<{ decide: [approval: Approval, decision: Decision] }>()
</script>

<template>
  <aside class="assistant-panel assistant-trace" aria-label="调用过程">
    <p class="assistant-kicker">03 / TRACE</p>
    <h3>调用过程</h3>
    <p v-if="!active" class="assistant-muted">提问后会显示后台保存的调用、来源和错误。旧消息可重新读取记录。</p>
    <template v-else>
      <p class="assistant-mono">请求 {{ active.id }} · 快照 #{{ active.scope.snapshot_id }}{{ active.scope.run_id === null ? '' : ` · 运行 #${active.scope.run_id}` }}</p>
      <p v-if="active.jobId" class="assistant-mono">任务 {{ active.jobId }}</p>
      <p v-if="!active.events.length" class="assistant-muted">尚未读到调用事件。</p>
      <ol v-else class="assistant-trace-list">
        <li v-for="event in active.events" :key="`${event.requestId}:${event.sequence}`" :data-event="event.kind">
          <span class="assistant-event-number">{{ String(event.sequence).padStart(2, '0') }}</span>
          <template v-if="event.kind === 'action'">
            <h4>{{ event.tool }} <span v-if="event.role">{{ gisRoleLabels[event.role] }} · </span><span>{{ event.state === 'running' ? '调用' : '待审批' }}</span></h4>
            <ApprovalPanel v-if="event.approval" :approval="event.approval" :state="approvals[event.approval.id]" @decide="(approval, decision) => emit('decide', approval, decision)" />
            <p v-else-if="event.state === 'pending_approval'" class="assistant-muted">审批仅限发起时的登录会话；此会话未获操作凭证。</p>
          </template>
          <template v-else-if="event.kind === 'result'">
            <h4>{{ event.tool }} <span>已返回</span></h4>
            <ResultCitation :result="event" :scope="active.scope" />
          </template>
          <div v-else-if="event.kind === 'error'" class="assistant-warning">
            <h4>{{ event.tool ? `${event.tool} · 工具错误` : '回复错误' }} <span v-if="event.role">· {{ gisRoleLabels[event.role] }}</span></h4>
            <p>{{ event.message }} <code>{{ event.code }}</code></p>
          </div>
          <h4 v-else-if="event.kind === 'done'" :class="{ 'assistant-warning': event.status === 'failed' }">
            {{ event.status === 'succeeded' ? '后台已完成' : '后台已结束 · 失败' }}
          </h4>
        </li>
      </ol>
    </template>
    <section class="assistant-isolated" aria-label="隔离研究运行器" data-testid="assistant-sandbox-unavailable">
      <h4>T2 / 研究代码执行未启用</h4>
      <p>尚未部署并验收 OS 级隔离运行器。不会在宿主上执行 Python 或 SQL。</p>
    </section>
  </aside>
</template>
