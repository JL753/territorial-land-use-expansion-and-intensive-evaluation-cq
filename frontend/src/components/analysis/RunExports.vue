<script setup lang="ts">
import { ref } from 'vue'
import { analysisApi, type ExportFormat, type Run } from '../../api/analysis'
import { useAnalysisQuery } from './useAnalysisQuery'

const props = defineProps<{ run: Run }>()
const preview = ref(false)
const { data, loading, problem, reload } = useAnalysisQuery((signal) => preview.value ? analysisApi.report(props.run.run_id, signal) : null)
const formats: { format: ExportFormat; label: string }[] = [
  { format: 'csv', label: '下载 CSV' }, { format: 'geojson', label: '下载 GeoJSON' },
  { format: 'report', label: '下载报告' }, { format: 'zip', label: '下载 ZIP' },
]
</script>

<template>
  <section v-if="run.status === 'succeeded'" class="exports" aria-label="固定运行的成果导出">
    <div class="research-actions">
      <template v-for="item in formats" :key="item.format">
        <a v-if="run.artifacts[item.format === 'zip' ? 'report' : item.format]" :data-export="item.format" :href="analysisApi.exportUrl(run.run_id, item.format)" download>{{ item.label }}</a>
      </template>
      <button v-if="run.artifacts.report" type="button" data-action="preview-report" :aria-expanded="preview" @click="preview = !preview">{{ preview ? '关闭报告' : '预览报告' }}</button>
    </div>
    <p v-if="loading" role="status">正在读取固定运行的报告…</p>
    <p v-else-if="problem" class="research-warning" role="alert">{{ problem }} <button type="button" @click="reload">重试</button></p>
    <pre v-else-if="data" aria-label="原始报告文本" tabindex="0">{{ data }}</pre>
  </section>
</template>

<style scoped>
.exports { margin-top: .75rem; border-top: 1px solid var(--line); }
a { padding: .28rem .42rem; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; max-height: 22rem; overflow: auto; background: var(--surface-field); padding: .85rem; }
</style>
