<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Run } from '../../api/analysis'
import type { ChartOption } from './echartsSetup'
import { useRenderedChart } from './useRenderedChart'

const props = defineProps<{ kind: string; title: string; alt: string; options: ChartOption | null; run: Run; year: number | null }>()
const emit = defineEmits<{ pick: [data: Record<string, unknown>] }>()
const host = ref<HTMLElement | null>(null)
const { rendered, toPng } = useRenderedChart(host, computed(() => props.options), (data) => emit('pick', data))
function downloadPng() {
  const data = toPng()
  if (!data) return
  const anchor = document.createElement('a')
  anchor.href = data
  anchor.download = `analysis-${props.run.run_id}-${props.kind}-${props.year ?? 'all'}-snapshot${props.run.snapshot_id}.png`
  anchor.click()
}
</script>

<template>
  <section class="chart-panel" :data-chart="kind" role="figure" :aria-label="alt">
    <header class="chart-head">
      <h4>{{ title }}</h4>
      <span class="research-ident">运行 #{{ run.run_id }} · 快照 #{{ run.snapshot_id }} · {{ run.method_version }}</span>
      <button type="button" data-action="chart-png" :disabled="!rendered" @click="downloadPng">下载图表 PNG</button>
    </header>
    <div ref="host" class="chart-host" aria-hidden="true" />
    <p v-if="!rendered" class="research-muted">没有可绘制的行或当前环境无法渲染图形；数值仍可在同一运行的结果表核对。</p>
    <details v-if="$slots.default">
      <summary>图表表格视图</summary><div class="chart-table" tabindex="0" role="region" :aria-label="`${title}数值`"><slot /></div>
    </details>
  </section>
</template>

<style scoped>
.chart-panel { padding: .65rem; border-top: 1px solid var(--line); min-width: 0; }
.chart-table { overflow: auto; max-height: 19rem; }
.chart-head { display: flex; gap: .6rem; align-items: baseline; flex-wrap: wrap; }
.chart-head h4 { margin: 0 0 .3rem; flex: 1 1 auto; }
.chart-head button { margin-left: auto; }
.chart-host { height: clamp(18rem, 38svh, 24rem); width: 100%; }
</style>
