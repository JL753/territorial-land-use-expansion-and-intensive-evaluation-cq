<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { isId, type AgentStatus, type ReplyScope, type Provider } from '../../api/agent'
import type { Run } from '../../api/analysis'

const props = defineProps<{
  status: AgentStatus | null; busy: boolean; scopeBusy: boolean; pinnedRun: Run | null
  snapshots: { id: number; summary: string }[]; runs: Run[]; moreSnapshots: boolean; moreRuns: boolean; scopeProblem: string
}>()
const emit = defineEmits<{ send: [scope: ReplyScope, question: string]; versions: []; runs: [] }>()
const snapshot = defineModel<number | null>('snapshot', { required: true })
const run = defineModel<number | null>('run', { required: true })
const text = ref('')
const prompts = [
  { label: '资料覆盖', question: '请核对所选资料快照的覆盖范围、可用期次和缺件，并列出依据。' },
  { label: '成果解读', question: '请解释所选分析运行的主要指标、方法口径和适用限制，并引用可核验证据。' },
  { label: '研究报告', question: '请基于所选运行整理研究结论、数据来源与质量限制，区分已验证结果和缺测。' },
]
function insertPrompt(question: string) {
  if (props.busy) return
  text.value = text.value.trim() ? (text.value + '\n' + question).slice(0, 4000) : question
}
const provider = ref<Provider>('ollama')
const approved = ref(false)
watch([snapshot, run, provider, text, () => props.status?.cloud_enabled], () => { approved.value = false }, { flush: 'sync' })

const allowed = computed(() => provider.value === 'ollama' ? props.status?.local_available === true
  : provider.value === 'cloud' && props.status?.cloud_enabled === true && approved.value)
const canSend = computed(() => !props.busy && !props.scopeBusy && isId(snapshot.value)
  && (run.value === null || props.pinnedRun?.run_id === run.value && props.pinnedRun.snapshot_id === snapshot.value)
  && allowed.value && text.value.trim().length > 0 && text.value.length <= 4000)

function send() {
  if (!canSend.value || !isId(snapshot.value)) return
  const question = text.value
  const scope: ReplyScope = { snapshot_id: snapshot.value, run_id: props.pinnedRun?.run_id ?? null,
    provider: provider.value, share_scope: provider.value === 'cloud' ? 'approved-summary' : '' }
  approved.value = false
  text.value = ''
  emit('send', scope, question)
}
</script>

<template>
  <form data-testid="assistant-composer" class="assistant-compose" @submit.prevent="send">
    <fieldset class="assistant-range">
      <legend>本次提问的固定范围</legend>
      <div class="assistant-range-fields">
        <label>资料快照
          <select v-model="snapshot" name="snapshot_id" :disabled="busy">
            <option v-if="snapshot === null" :value="null" disabled>选择资料快照</option>
            <option v-for="entry in snapshots" :key="entry.id" :value="entry.id">#{{ entry.id }}{{ entry.summary ? ` · ${entry.summary}` : '' }}</option>
          </select>
        </label>
        <label>分析运行
          <select v-model="run" name="run_id" :disabled="busy || snapshot === null || scopeBusy">
            <option :value="null">不绑定分析运行</option>
            <option v-for="entry in runs" :key="entry.run_id" :value="entry.run_id">#{{ entry.run_id }} · {{ entry.title }}</option>
          </select>
        </label>
      </div>
      <div v-if="moreSnapshots || moreRuns" class="assistant-controls">
        <button v-if="moreSnapshots" type="button" :disabled="busy" @click="emit('versions')">加载更多快照</button>
        <button v-if="moreRuns" type="button" :disabled="busy" @click="emit('runs')">加载更多运行</button>
      </div>
      <p v-if="scopeProblem" class="assistant-warning" role="alert">{{ scopeProblem }}</p>
      <p v-else-if="scopeBusy" class="assistant-muted" role="status">正在核对快照和运行…</p>
      <p v-else-if="pinnedRun" class="assistant-muted" data-testid="assistant-pinned-run">{{ pinnedRun.method_version }} · {{ pinnedRun.region_codes.length }} 个区县 · {{ pinnedRun.available_years.join(' / ') || '无可用年份' }}</p>
      <p v-else class="assistant-muted">只查询所选快照；排名与运行报告需要选择已发布的成果。</p>
    </fieldset>
    <fieldset class="assistant-provider" aria-describedby="assistant-provider-scope">
      <legend>模型服务</legend>
      <div id="assistant-provider-scope" class="assistant-privacy">
        <p>本地 Ollama 在本机处理问题、同范围的近期本地会话，以及已授权的工具摘要。</p>
        <p v-if="status?.cloud_enabled"><strong>已配置的 OpenAI 兼容云端</strong>仅收问题意图类别、快照编号和资料覆盖计数；绑定运行时另含运行编号、类型、是否有结果、区县数、期次和白名单指标汇总。不发送问题原文、会话历史、县级明细、文件原件或全库；云端不调用工具。</p>
        <p v-else>云端未启用或状态未核实；不会因本地不可用自动切换。</p>
      </div>
      <div class="assistant-controls assistant-radios">
        <label><input v-model="provider" type="radio" name="provider" value="ollama" :disabled="busy"> 本地 Ollama</label>
        <label><input v-model="provider" type="radio" name="provider" value="cloud" :disabled="busy || !status?.cloud_enabled"> 云端（需授权）</label>
      </div>
    </fieldset>
    <div class="assistant-controls assistant-prompts" role="group" aria-label="研究提问模板">
      <button v-for="item in prompts" :key="item.label" type="button" :disabled="busy" @click="insertPrompt(item.question)">{{ item.label }}</button>
    </div>
    <label class="assistant-question">研究问题
      <textarea v-model="text" name="text" maxlength="4000" rows="3" placeholder="例如：查询已选运行的 2020 年排名及其来源" :disabled="busy" />
    </label>
    <label v-if="provider === 'cloud' && status?.cloud_enabled" class="assistant-consent">
      <input v-model="approved" type="checkbox" name="share_scope" :disabled="busy">
      仅本次授权向已配置的云端发送上述摘要（不含问题原文）
    </label>
    <div class="assistant-controls assistant-submit">
      <span class="assistant-muted">{{ text.length }} / 4000</span>
      <button type="submit" data-action="send-reply" class="assistant-primary" :disabled="!canSend">发送问题</button>
    </div>
  </form>
</template>
