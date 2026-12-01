<script setup lang="ts">
import { onScopeDispose, ref } from 'vue'
import { ApiError, errorMessage } from '../../api/http'
import { libraryApi, type Conflict } from '../../api/library'
import { useLibraryPage } from './useLibraryPage'
import EvidenceDetails from './EvidenceDetails.vue'
import PageControls from './PageControls.vue'

const props = defineProps<{ epoch: number }>()
const emit = defineEmits<{ changed: [] }>()
const { data, page, busy, problem, refresh } = useLibraryPage((page, signal) => {
  void props.epoch
  return libraryApi.conflicts(page, signal)
})
const selected = ref<{ conflict: number; fact: number } | null>(null)
const reason = ref('')
const saving = ref(false)
const notice = ref('')
const failed = ref(false)
const lifetime = new AbortController()
onScopeDispose(() => lifetime.abort())

function choose(conflict: number, fact: number) {
  selected.value = { conflict, fact }; reason.value = ''; notice.value = ''
}

async function resolve(item: Conflict, decision: 'accept' | 'exclude') {
  if (!data.value || !item.applicable || !reason.value.trim() || selected.value?.conflict !== item.conflict_id || saving.value) return
  saving.value = true; notice.value = ''; failed.value = false
  try {
    await libraryApi.resolve(item.conflict_id, { decision, candidate_id: selected.value.fact,
      reason: reason.value.trim(), expected_revision: data.value.revision,
    }, lifetime.signal)
    selected.value = null
    reason.value = ''
    emit('changed')
    refresh()
    notice.value = decision === 'accept' ? '已采用候选并发布新快照；历史值仍可查。' : '已记录排除理由，当前选值未改变。'
  } catch (error) {
    if (lifetime.signal.aborted) return
    failed.value = true
    notice.value = errorMessage(error)
    if (error instanceof ApiError && error.status === 409) {
      notice.value += ' 已刷新比较依据；请重新选择，不会自动重提。'
      selected.value = null
      reason.value = ''
      emit('changed')
      refresh()
    }
  } finally { saving.value = false }
}
</script>

<template>
  <section aria-labelledby="conflicts-title">
    <h2 id="conflicts-title">候选值核对</h2>
    <p class="muted">采用或排除前请核对统计范围与原件；写入绑定下方修订，不修改旧快照。</p>
    <p v-if="notice" :role="failed ? 'alert' : 'status'" :class="{ 'library-warning': failed }">{{ notice }}</p>
    <p v-if="busy" role="status">正在读取核对队列…</p>
    <p v-else-if="problem" role="alert" class="library-warning">{{ problem }} <button @click="refresh">重试</button></p>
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
            <button type="button" :disabled="!item.applicable || saving || candidate.value_text === null" @click="choose(item.conflict_id, candidate.fact_id)">核对这条候选</button>
          </article>
        </div>
        <fieldset v-if="selected?.conflict === item.conflict_id" :disabled="saving">
          <legend>候选事实 #{{ selected.fact }}</legend>
          <label>核对理由<input v-model="reason" maxlength="255" placeholder="记录原件位置和取舍原因"></label>
          <div class="library-actions"><button type="button" class="primary" :disabled="!reason.trim()" @click="resolve(item, 'accept')">采用修订值</button>
            <button type="button" :disabled="!reason.trim()" @click="resolve(item, 'exclude')">排除并保留证据</button>
          </div>
        </fieldset>
      </details>
      <PageControls v-model:page="page" :count="data.count" :next="data.next" />
    </template>
  </section>
</template>
