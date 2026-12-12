<script setup lang="ts">
import { nextTick, onScopeDispose, ref, watch } from 'vue'
import { ApiError, errorMessage } from '../../api/http'
import { libraryApi, type Candidate, type Conflict } from '../../api/library'
import UiButton from '../ui/UiButton.vue'
import UiDialog from '../ui/UiDialog.vue'
import { useLibraryPage } from './useLibraryPage'
import EvidenceDetails from './EvidenceDetails.vue'
import PageControls from './PageControls.vue'

const props = defineProps<{ epoch: number }>()
const emit = defineEmits<{ changed: [] }>()
const { data, page, busy, problem, refresh } = useLibraryPage((page, signal) => {
  void props.epoch
  return libraryApi.conflicts(page, signal)
})
const selected = ref<{ item: Conflict; candidate: Candidate; revision: number } | null>(null)
const heading = ref<HTMLElement>()
const reviewing = ref(false)
const reason = ref('')
const saving = ref(false)
const notice = ref('')
const failed = ref(false)
const lifetime = new AbortController()
onScopeDispose(() => lifetime.abort())
watch(reviewing, (open) => { if (!open) { selected.value = null; reason.value = '' } })

function choose(item: Conflict, candidate: Candidate) {
  if (!data.value || !item.applicable || saving.value || candidate.value_text === null) return
  selected.value = { item, candidate, revision: data.value.revision }
  reason.value = ''; notice.value = ''; failed.value = false
  reviewing.value = true
}

async function updateAfterDecision() {
  reviewing.value = false
  emit('changed')
  refresh()
  await nextTick()
  heading.value?.focus()
}

async function resolve(decision: 'accept' | 'exclude') {
  const review = selected.value
  if (!review || !reason.value.trim() || saving.value) return
  if (data.value?.revision !== review.revision) {
    failed.value = true
    notice.value = '比较依据已更新，请重新选择；不会自动重提。'
    await updateAfterDecision()
    return
  }
  saving.value = true; notice.value = ''; failed.value = false
  try {
    await libraryApi.resolve(review.item.conflict_id, { decision, candidate_id: review.candidate.fact_id,
      reason: reason.value.trim(), expected_revision: review.revision,
    }, lifetime.signal)
    if (lifetime.signal.aborted) return
    notice.value = decision === 'accept' ? '已采用候选并发布新快照；历史值仍可查。' : '已记录排除理由，当前选值未改变。'
    await updateAfterDecision()
  } catch (error) {
    if (lifetime.signal.aborted) return
    failed.value = true
    notice.value = errorMessage(error)
    if (error instanceof ApiError && error.status === 409) {
      notice.value += ' 已刷新比较依据；请重新选择，不会自动重提。'
      await updateAfterDecision()
    }
  } finally { saving.value = false }
}
</script>

<template>
  <section aria-labelledby="conflicts-title">
    <h2 id="conflicts-title" ref="heading" tabindex="-1">候选值核对</h2>
    <p class="muted">采用或排除前请核对统计范围与原件；写入绑定所选修订，不修改旧快照。</p>
    <p v-if="notice && !reviewing" :role="failed ? 'alert' : 'status'" :class="{ 'library-warning': failed }">{{ notice }}</p>
    <p v-if="busy" role="status">正在读取核对队列…</p>
    <p v-else-if="problem" role="alert" class="library-warning">{{ problem }} <button type="button" @click="refresh">重试</button></p>
    <template v-else-if="data">
      <p class="library-tag">快照 #{{ data.snapshot_id }} · 修订 {{ data.revision }}</p>
      <p v-if="!data.results.length" class="muted">没有待处理的竞值记录；缺口径等问题在批次记录中。</p>
      <details v-for="item in data.results" :key="item.conflict_id" class="asset-card">
        <summary>#{{ item.conflict_id }} · {{ item.region_code }} · {{ item.year }} 年 · {{ item.indicator_key }} / {{ item.unit }}</summary>
        <p v-if="!item.applicable" class="library-warning">所选快照的比较依据已改变。请核对兼容区划与现值后重新导入。</p>
        <div class="compare-grid">
          <article><h3>核对时的已选值</h3><p>{{ item.current?.value_text ?? '未选定' }}<span v-if="item.current"> {{ item.unit }}</span></p><EvidenceDetails v-if="item.current" :items="item.current.evidence" /></article>
          <article v-for="candidate in item.candidates" :key="candidate.fact_id">
            <h3>候选 · {{ candidate.value_text ?? '无法读取' }} {{ item.unit }}</h3>
            <EvidenceDetails :items="candidate.evidence" />
            <button type="button" :disabled="!item.applicable || saving || candidate.value_text === null" @click="choose(item, candidate)">核对这条候选</button>
          </article>
        </div>
      </details>
      <PageControls v-model:page="page" :count="data.count" :next="data.next" />
    </template>
    <UiDialog v-model="reviewing" title="核对统计候选值" :locked="saving">
      <template v-if="selected">
        <p class="library-tag">候选事实 #{{ selected.candidate.fact_id }} · 修订 {{ selected.revision }}</p>
        <p>{{ selected.item.region_code }} · {{ selected.item.year }} 年 · {{ selected.item.indicator_key }}</p>
        <p>当前值：{{ selected.item.current?.value_text ?? '未选定' }}；候选值：{{ selected.candidate.value_text }} {{ selected.item.unit }}</p>
        <EvidenceDetails :items="selected.candidate.evidence" />
        <label class="library-fields">核对理由<input v-model="reason" :disabled="saving" maxlength="255" placeholder="记录原件位置和取舍原因"></label>
        <p v-if="notice && failed" role="alert" class="library-warning">{{ notice }}</p>
        <div class="library-actions">
          <UiButton variant="primary" data-decision="accept" :disabled="!reason.trim()" :loading="saving" @click="resolve('accept')">采用修订值</UiButton>
          <UiButton data-decision="exclude" :disabled="!reason.trim() || saving" @click="resolve('exclude')">排除并保留证据</UiButton>
        </div>
      </template>
    </UiDialog>
  </section>
</template>
