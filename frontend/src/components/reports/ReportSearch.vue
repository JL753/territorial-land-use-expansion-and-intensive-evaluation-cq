<script setup lang="ts">
import { ref, watch } from 'vue'
import { type RunKind, type RunListFilters } from '../../api/analysis'
import UiButton from '../ui/UiButton.vue'

export type ReportFilters = Omit<RunListFilters, 'status' | 'page'>
const props = defineProps<{ activeSnapshot?: number; initialFilters?: ReportFilters }>()
const emit = defineEmits<{ apply: [filters: ReportFilters] }>()
type ReportDraft = { kind: RunKind | ''; snapshot: string; boundary: string; year: string; county: string; method: string }
const blank = (): ReportDraft => ({ kind: '', snapshot: '', boundary: '', year: '', county: '', method: '' })
function draftFromFilters(filters?: ReportFilters): ReportDraft {
  return { kind: filters?.kind ?? '', snapshot: filters?.snapshot_id ? String(filters.snapshot_id) : '',
    boundary: filters?.boundary_edition_id ? String(filters.boundary_edition_id) : '',
    year: filters?.year ? String(filters.year) : '', county: filters?.region_code ?? '', method: filters?.method_version ?? '' }
}
const draft = ref(draftFromFilters(props.initialFilters))
watch(() => props.initialFilters, (value) => { draft.value = draftFromFilters(value) }, { deep: true })
function apply() {
  const item = draft.value
  emit('apply', { kind: item.kind || undefined,
    snapshot_id: item.snapshot ? Number(item.snapshot) : undefined,
    boundary_edition_id: item.boundary ? Number(item.boundary) : undefined,
    year: item.year ? Number(item.year) : undefined, region_code: item.county || undefined,
    method_version: item.method || undefined })
}
function useActiveSnapshot() { if (!props.activeSnapshot) return; draft.value.snapshot = String(props.activeSnapshot); apply() }
function clear() { draft.value = blank(); emit('apply', {}) }
</script>

<template>
  <form class="report-search" aria-label="报告筛选" @submit.prevent="apply">
    <div class="report-fields">
      <label>研究类型<select v-model="draft.kind" name="kind">
        <option value="">全部类型</option><option value="expansion">建设用地扩张</option>
        <option value="intensive">集约利用评价</option><option value="association">扩张与集约关联</option>
      </select></label>
      <label>快照 ID<input v-model.trim="draft.snapshot" name="snapshot_id" inputmode="numeric" pattern="[1-9][0-9]{0,14}" maxlength="15" placeholder="全部快照"></label>
      <label>结果年份<input v-model.trim="draft.year" name="year" type="number" min="1" max="9999" placeholder="不限年份"></label>
      <label>边界版本 ID<input v-model.trim="draft.boundary" name="boundary_edition_id" inputmode="numeric" pattern="[1-9][0-9]{0,14}" maxlength="15" placeholder="全部版本"></label>
      <label>区县代码<input v-model.trim="draft.county" name="region_code" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" placeholder="六位行政区代码"></label>
      <label>方法版本<input v-model.trim="draft.method" name="method_version" maxlength="64" placeholder="完整方法版本"></label>
    </div>
    <div class="research-actions"><UiButton type="submit" variant="primary">筛选报告</UiButton><UiButton @click="clear">清除条件</UiButton><UiButton v-if="activeSnapshot" @click="useActiveSnapshot">仅活动快照 #{{ activeSnapshot }}</UiButton></div>
  </form>
</template>

<style scoped>
.report-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 9.5rem), 1fr)); gap: .7rem; }
.report-fields label { display: grid; align-content: start; gap: .35rem; min-width: 0; color: var(--text-body); font-size: .85rem; }
.report-fields :is(input, select) { width: 100%; }
.report-search .research-actions { margin-bottom: 0; }
</style>
