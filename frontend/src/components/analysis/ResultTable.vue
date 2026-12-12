<script setup lang="ts">
import type { Metric, ResultRow } from '../../api/analysis'

defineProps<{ rows: ResultRow[]; runId: number; selected: string | null; metric?: Metric; names?: Record<string, string> }>()
defineEmits<{ select: [row: ResultRow] }>()
const formats = new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 12 })
</script>

<template>
  <div v-if="rows.length" class="rows-scroll" tabindex="0" role="region" aria-label="分析结果表">
    <table>
      <caption>运行 #{{ runId }} · {{ metric?.label || '已发布结果' }}</caption>
      <thead><tr><th scope="col">区县</th><th scope="col">期次</th><th scope="col">数值</th><th scope="col">单位</th></tr></thead>
      <tbody>
        <tr v-for="row in rows" :key="`${row.region_code}:${row.year}:${row.metric}`" :class="{ selected: selected === row.region_code }">
          <td><button type="button" :data-region="row.region_code" :aria-pressed="selected === row.region_code" @click="$emit('select', row)">
            {{ names?.[row.region_code] ? `${names[row.region_code]} · ${row.region_code}` : row.region_code }}
          </button></td>
          <td>{{ row.start_year === null ? row.year : `${row.start_year}–${row.year}` }}</td>
          <td>{{ row.value === null ? '缺测' : formats.format(row.value) }}</td>
          <td>{{ row.unit }}</td>
        </tr>
      </tbody>
    </table>
  </div>
  <p v-else class="research-muted">没有符合当前期次和指标的结果行。</p>
</template>

<style scoped>
.rows-scroll { max-height: 18rem; overflow: auto; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; white-space: nowrap; text-align: left; }
caption { text-align: left; padding: .4rem .5rem; color: var(--text-muted); }
th, td { border-bottom: 1px solid var(--line); padding: .4rem .5rem; }
th { position: sticky; top: 0; background: var(--surface-inset); }
tr.selected { background: var(--surface-selected); }
</style>
