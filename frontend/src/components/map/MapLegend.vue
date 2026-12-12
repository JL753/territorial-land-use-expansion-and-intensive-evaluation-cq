<script setup lang="ts">
import { computed } from 'vue'
import type { Metric } from '../../api/analysis'
import { legendMarks } from './metricStyle'

const props = defineProps<{ metric: Metric }>()
const marks = computed(() => legendMarks(props.metric))
</script>

<template>
  <section class="map-legend" aria-label="统一指标图例" :data-legend-metric="metric.key">
    <p><strong>{{ metric.label }}（{{ metric.unit }}）</strong> <span class="research-muted">固定运行色阶 · 各期共用</span></p>
    <ul aria-label="色阶分级"><li v-for="entry in marks" :key="entry.label"><span class="swatch" :style="{ backgroundColor: entry.fill }" aria-hidden="true" />{{ entry.label }}</li></ul>
  </section>
</template>

<style scoped>
.map-legend { display: grid; gap: .4rem; padding: .65rem; border-top: 1px solid var(--line); }
p, ul { margin: 0; }
p span { margin-left: .35rem; }
ul { display: flex; flex-wrap: wrap; gap: .35rem .9rem; padding: 0; list-style: none; }
li { display: inline-flex; gap: .35rem; align-items: center; font-variant-numeric: tabular-nums; }
.swatch { width: .95rem; height: .7rem; outline: 1px solid var(--line-strong); }
</style>
