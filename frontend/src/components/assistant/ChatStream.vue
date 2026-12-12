<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AgentPage, Message, ReplyScope } from '../../api/agent'
import type { ReplyPhase, ReplyView } from './useAssistantReply'
import AssistantText from './AssistantText.vue'
import { isEvidenceProof } from './citations'

const props = defineProps<{ history: AgentPage<Message> | null; active: ReplyView | null; loading: boolean; problem: string; latest: number }>()
const page = defineModel<number>('page', { required: true })
const emit = defineEmits<{ read: [message: Message]; resume: []; reload: [] }>()

function scopeLabel(scope: ReplyScope) {
  return `${scope.provider === 'ollama' ? '本地 Ollama' : '云端摘要'} · 快照 #${scope.snapshot_id}${scope.run_id === null ? ' · 未绑定运行' : ` · 运行 #${scope.run_id}`}`
}
const phases: Record<ReplyPhase, string> = {
  submitting: '正在提交', reading: '读取已保存事件', reconnecting: '连接断开，正在续读',
  succeeded: '回复完成', failed: '回复失败', interrupted: '读取中断',
}
const rows = computed(() => (props.history?.results ?? []).filter((row) => row.request_id !== props.active?.id || props.active.question === null))
const proof = computed(() => {
  const reply = props.active
  return reply?.events.some((event) => event.kind === 'result' && isEvidenceProof(event, reply.scope)) ?? false
})
const pane = ref<HTMLElement | null>(null)
watch(() => props.active?.id, () => {
  if (props.active?.question !== null && pane.value) pane.value.scrollTop = pane.value.scrollHeight
}, { flush: 'post' })
</script>

<template>
  <section ref="pane" class="assistant-transcript" aria-label="会话历史和本次回复">
    <p v-if="loading" class="assistant-muted" role="status">正在读取保存的历史…</p>
    <p v-else-if="problem" class="assistant-warning" role="alert">{{ problem }} <button type="button" @click="emit('reload')">重试</button></p>
    <p v-else-if="!rows.length && !active" class="assistant-empty">还没有消息。先选定快照，再向研究助理提问。</p>
    <ol v-if="rows.length" class="assistant-messages">
      <li v-for="row in rows" :key="row.id" :data-role="row.role">
        <div class="assistant-message-meta">
          <strong>{{ row.role === 'user' ? '研究员' : row.request_id === active?.id && proof ? '已核验证据摘要' : '助理回复 · 核验见调用记录' }}</strong><span>{{ scopeLabel(row) }}</span>
        </div>
        <AssistantText v-if="row.role === 'assistant'" :text="row.text" />
        <p v-else class="assistant-text">{{ row.text }}</p>
        <button v-if="row.role === 'user' || !rows.some((item) => item.request_id === row.request_id && item.role === 'user')"
          type="button" data-action="read-turn" :aria-pressed="active?.id === row.request_id" @click="emit('read', row)">
          {{ active?.id === row.request_id ? '正在显示调用记录' : '读取调用记录' }}
        </button>
      </li>
    </ol>
    <div v-if="!loading && (page > 1 || history?.next)" class="assistant-controls" aria-label="历史消息分页">
      <button type="button" :disabled="page <= 1" @click="page--">上一页</button>
      <span>第 {{ page }} / {{ latest }} 页</span>
      <button type="button" :disabled="!history?.next" @click="history?.next && (page = history.next)">下一页</button>
      <button v-if="latest > page + 1" type="button" @click="page = latest">最新一页</button>
    </div>
    <div v-if="active" class="assistant-active" aria-label="当前请求">
      <div class="assistant-message-meta">
        <strong>{{ active.question === null ? '历史调用记录' : '本次提问' }}</strong><span>{{ scopeLabel(active.scope) }}</span>
      </div>
      <p v-if="active.question !== null" class="assistant-text">{{ active.question }}</p>
      <p class="assistant-phase" data-testid="assistant-reply-status" :data-state="active.phase" role="status">{{ phases[active.phase] }}</p>
      <p v-if="active.problem" class="assistant-warning" role="alert">{{ active.problem }}</p>
      <button v-if="active.phase === 'interrupted'" type="button" data-action="resume-stream" @click="emit('resume')">继续读取（不重发）</button>
      <div v-if="active.text && (active.question !== null || !rows.some((item) => item.request_id === active?.id && item.role === 'assistant'))" class="assistant-answer">
        <strong>{{ proof ? '已核验证据摘要' : '模型说明 · 非已核验结论' }}</strong><AssistantText :text="active.text" data-testid="assistant-reply-text" />
      </div>
    </div>
  </section>
</template>
