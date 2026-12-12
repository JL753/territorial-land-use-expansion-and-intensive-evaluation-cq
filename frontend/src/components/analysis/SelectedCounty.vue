<script setup lang="ts">
import { computed } from 'vue'
import { analysisApi, type Metric, type Run } from '../../api/analysis'
import type { SelectionFocus } from '../../stores/selection'
import ResultEvidence from './ResultEvidence.vue'
import { periodLabel, resultNumber } from './resultText'
import { useAnalysisQuery } from './useAnalysisQuery'

const props = defineProps<{ run: Run; county: string; name?: string; year: number | null; metric?: Metric }>()
const emit = defineEmits<{ pick: [focus: Partial<SelectionFocus>] }>()
const { data, loading, problem, reload } = useAnalysisQuery((signal) => props.metric
  ? analysisApi.rows(props.run.run_id, { region_code: props.county, metric: props.metric.key }, signal) : null)
const { data: rank } = useAnalysisQuery((signal) => props.year !== null && props.metric?.key !== 'topsis_rank'
  && props.run.metrics.some((item) => item.key === 'topsis_rank' && item.years.includes(props.year ?? 0))
  ? analysisApi.rows(props.run.run_id, { region_code: props.county, metric: 'topsis_rank', year: props.year }, signal) : null)
const current = computed(() => data.value?.results.find((row) => row.region_code === props.county && row.year === props.year))
</script>

<template>
  <section class="county" aria-label="所选区县" :data-selected-county="county">
    <p class="county-title"><strong>{{ name || county }}</strong> <span v-if="name" class="research-ident">{{ county }}</span></p>
    <p class="research-ident">运行 #{{ run.run_id }} · 快照 #{{ run.snapshot_id }}</p>
    <p v-if="loading" role="status">正在读取区县结果…</p>
    <p v-else-if="problem" role="alert" class="research-warning">{{ problem }} <button type="button" @click="reload">重试</button></p>
    <template v-else>
      <div v-if="current" class="county-value">
        <span>{{ metric?.label }} · {{ periodLabel(current.year, current.start_year) }}</span>
        <strong>{{ resultNumber(current.value) }} <small v-if="current.value !== null">{{ current.unit }}</small></strong>
      </div>
      <p v-else class="research-muted">该区县此期没有已发布的结果行。</p>
      <p v-if="rank?.results[0]" class="research-muted">同年集约排名：{{ resultNumber(rank.results[0].value) }}</p>
      <details v-if="data && data.results.length > 1">
        <summary>本指标期次追踪</summary>
        <ul class="county-times"><li v-for="row in data.results" :key="`${row.year}:${row.start_year}`">
          <button type="button" :aria-pressed="row.year === year" @click="emit('pick', { year: row.year })">{{ periodLabel(row.year, row.start_year) }}</button>
          {{ resultNumber(row.value) }} <span v-if="row.value !== null">{{ row.unit }}</span>
        </li></ul>
      </details>
      <ResultEvidence v-if="current?.evidence_key" :key="current.evidence_key" :run-id="run.run_id" :evidence-key="current.evidence_key" />
    </template>
  </section>
</template>

<style scoped>
.county p { margin: .45rem 0; }
.county-title strong { font-size: 1.12rem; }
.county-value { display: grid; gap: .35rem; padding: .5rem 0; }
.county-value strong { font-size: 1.2rem; overflow-wrap: anywhere; color: var(--text-heading); }
.county-times { display: grid; gap: .3rem; padding: 0; list-style: none; }
summary { cursor: pointer; }
</style>
