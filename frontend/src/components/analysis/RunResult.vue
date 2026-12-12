<script setup lang="ts">
import { computed } from 'vue'
import type { ResultRow, Run } from '../../api/analysis'
import { orderedYears, selectionQuery, type ResultSelection, type SelectionFocus } from '../../stores/selection'
import ResultRows from './ResultRows.vue'
import RunExports from './RunExports.vue'

const props = defineProps<{ run: Run; focus: ResultSelection }>()
const emit = defineEmits<{ pick: [focus: Partial<SelectionFocus>] }>()
const metric = computed(() => props.run.metrics.find((item) => item.key === props.focus.metric))
function select(row: ResultRow) { emit('pick', { regionCode: row.region_code, year: row.year, metric: row.metric }) }
</script>

<template>
  <div class="run-result">
    <template v-if="run.metrics.length">
      <div class="research-actions">
        <label>年份 <select :value="focus.year" @change="$emit('pick', { year: Number(($event.target as HTMLSelectElement).value) })">
          <option v-for="year in orderedYears(run.available_years)" :key="year" :value="year">{{ year }}</option>
        </select></label>
        <label>指标 <select :value="focus.metric" @change="$emit('pick', { metric: ($event.target as HTMLSelectElement).value })">
          <option v-for="item in run.metrics" :key="item.key" :value="item.key">{{ item.label }}（{{ item.unit }}）</option>
        </select></label>
        <RouterLink :to="{ path: '/map', query: selectionQuery(focus) }">在专题地图打开当前选择</RouterLink>
      </div>
      <ResultRows :run="run" :year="focus.year" :metric="metric" :selected="focus.regionCode" @select="select" />
      <RunExports :run="run" />
    </template>
    <p v-else>任务已结束，但没有可发布的指标。</p>
    <details class="method">
      <summary>固定参数与质量说明</summary>
      <p class="research-ident">边界版本 #{{ run.boundary_edition_id }} · 请求范围 {{ run.region_codes.length }} 县</p>
      <pre tabindex="0">{{ JSON.stringify({ 参数: run.parameters, 质量: run.quality }, null, 2) }}</pre>
    </details>
  </div>
</template>

<style scoped>
.method { margin-top: .7rem; padding-top: .6rem; border-top: 1px solid var(--line); }
.method summary { cursor: pointer; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; max-height: 20rem; overflow: auto; }
</style>
