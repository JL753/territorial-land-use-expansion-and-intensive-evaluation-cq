<script setup lang="ts">
import { ref, watch } from 'vue'
import { analysisApi, type Metric, type ResultRow, type Run } from '../../api/analysis'
import { useAnalysisQuery } from './useAnalysisQuery'
import ResultTable from './ResultTable.vue'

const props = defineProps<{ run: Run; year: number | null; metric?: Metric; selected: string | null; names?: Record<string, string> }>()
defineEmits<{ select: [row: ResultRow] }>()
const page = ref(1)
watch(() => [props.run.run_id, props.year, props.metric?.key], () => { page.value = 1 }, { flush: 'sync' })
const { data, loading, problem, reload } = useAnalysisQuery((signal) => props.year !== null && props.metric
  ? analysisApi.rows(props.run.run_id, { year: props.year, metric: props.metric.key, page: page.value }, signal) : null)
</script>

<template>
  <p v-if="loading" role="status">正在读取结果…</p>
  <p v-else-if="problem" class="research-warning" role="alert">{{ problem }} <button type="button" @click="reload">重试</button></p>
  <template v-else>
    <ResultTable :run-id="run.run_id" :rows="data?.results ?? []" :metric="metric" :selected="selected" :names="names" @select="$emit('select', $event)" />
    <div v-if="data && (data.next || page > 1)" class="research-actions" aria-label="结果表分页">
      <button type="button" :disabled="page <= 1" @click="page--">上一页</button>
      <span>第 {{ page }} 页 · 共 {{ data.count }} 行</span>
      <button type="button" :disabled="!data.next" @click="page++">下一页</button>
    </div>
  </template>
</template>
