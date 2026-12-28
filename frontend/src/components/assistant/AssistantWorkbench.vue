<script setup lang="ts">
import RunFocus from '../atlas/RunFocus.vue'
import { ref } from 'vue'
import { useAssistantScope } from './useAssistantScope'
import { useAssistantThreads } from './useAssistantThreads'
import { useAssistantReply } from './useAssistantReply'
import { useAssistantApprovals } from './useAssistantApprovals'
import { useAssistantExport } from './useAssistantExport'
import ActionLog from './ActionLog.vue'
import AuditPanel from './AuditPanel.vue'
import ChatStream from './ChatStream.vue'
import ReplyComposer from './ReplyComposer.vue'
import ThreadSidebar from './ThreadSidebar.vue'
import PageHeading from '../ui/PageHeading.vue'
import './assistant.css'

const showAudit = ref(false)
const { snapshot, run, current, service, refresh, pinnedRun, snapshotOptions, runOptions,
  moreVersions, moreRuns, hasMoreVersions, hasMoreRuns, scopeProblem, scopeBusy, reloadVersions } = useAssistantScope()
const { selected, title, creating, createProblem, threadPage, historyPage, threads, messages,
  currentTitle, latest, select, create } = useAssistantThreads()
const { active, busy, send, history, resume } = useAssistantReply(selected, messages.reload, service.reload)
const { entries, decide } = useAssistantApprovals(reloadVersions)
const { busy: exporting, problem: exportProblem, download } = useAssistantExport(selected)
const { data: status, loading: checkingStatus, problem: statusProblem } = service
</script>

<template>
  <section class="assistant-ui" aria-label="渝见 AI">
    <PageHeading kicker="RESEARCH ASSISTANT / 04" title="渝见 AI" description="固定资料范围，查看执行过程，逐条核对成果来源。">
      <template #actions>
        <button type="button" data-action="refresh-agent-status" :disabled="checkingStatus" @click="refresh">刷新服务与范围</button>
        <button type="button" data-action="open-audit" :aria-expanded="showAudit" @click="showAudit = !showAudit">{{ showAudit ? '关闭 AI 审计' : '查看 AI 审计' }}</button>
      </template>
    </PageHeading>
    <div class="assistant-telemetry" aria-label="工作区与模型状态">
      <a href="/admin/yujian/" target="_blank" rel="noopener" style="color:var(--text-brand)">管理员模型设置 ↗</a>
      <span v-if="current" class="assistant-mono" data-testid="assistant-current-version">活动快照 #{{ current.snapshot_id }} · 目录修订 {{ current.revision }}</span>
      <span v-else class="assistant-muted">当前目录未核实</span>
      <span v-if="checkingStatus" role="status">正在检查本地模型…</span>
      <span v-else-if="status?.local_available" class="assistant-online" data-testid="assistant-local-status" data-state="available">本地 Ollama 可用</span>
      <span v-else class="assistant-warning" data-testid="assistant-local-status" :data-state="status ? 'unavailable' : 'unknown'">{{ status ? '本地 Ollama 不可用' : '模型状态未核实' }}</span>
      <span class="assistant-muted">{{ status?.cloud_enabled ? '云端已配置 · 须逐条授权' : '云端未启用或未经核实' }}</span>
    </div>
    <div v-if="statusProblem || status && !status.local_available" class="assistant-service-note">
      <p class="assistant-warning" role="status">{{ statusProblem || status?.reason }}</p>
      <div class="assistant-controls"><RouterLink to="/data">数据中心</RouterLink><RouterLink to="/analysis">分析实验室</RouterLink></div>
    </div>
    <RunFocus v-if="pinnedRun" :run="pinnedRun" assistant />
    <p v-else class="assistant-muted">选定已发布运行即可使用渝见区县排序，无需模型。 <RouterLink to="/?source=archive&page=27">打开重庆实证归档问答</RouterLink></p>
    <AuditPanel v-if="showAudit" />
    <div class="assistant-grid">
      <ThreadSidebar v-model:title="title" v-model:page="threadPage" :selected="selected" :threads="threads.data.value"
        :loading="threads.loading.value" :problem="threads.problem.value" :creating="creating" :create-problem="createProblem"
        @select="select" @create="create" @refresh="threads.reload" />
      <section class="assistant-panel assistant-conversation" aria-label="对话">
        <header class="assistant-conversation-head">
          <div><p class="assistant-kicker">02 / CONVERSATION</p><h3>{{ selected ? currentTitle : '对话' }}</h3></div>
          <button v-if="selected" type="button" data-action="export-thread" :disabled="exporting" @click="download">导出会话 JSON</button>
        </header>
        <p v-if="exportProblem" class="assistant-warning" role="alert">{{ exportProblem }}</p>
        <p v-if="!selected" class="assistant-empty">从左侧选择已有会话，或新建研究会话。</p>
        <template v-else>
          <ChatStream v-model:page="historyPage" :history="messages.data.value" :active="active" :loading="messages.loading.value"
            :problem="messages.problem.value" :latest="latest" @read="history" @resume="resume" @reload="messages.reload" />
          <ReplyComposer :key="selected" v-model:snapshot="snapshot" v-model:run="run" :status="status" :busy="Boolean(busy)"
            :scope-busy="scopeBusy" :pinned-run="pinnedRun" :snapshots="snapshotOptions" :runs="runOptions" :scope-problem="scopeProblem"
            :more-snapshots="hasMoreVersions" :more-runs="hasMoreRuns" @send="send" @versions="moreVersions" @runs="moreRuns" />
        </template>
      </section>
      <ActionLog :active="active" :approvals="entries" @decide="decide" />
    </div>
  </section>
</template>
