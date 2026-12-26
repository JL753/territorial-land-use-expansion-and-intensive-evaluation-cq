<script setup lang="ts">
import type { Run } from '../../api/analysis'
import RunExports from '../analysis/RunExports.vue'
import UiButton from '../ui/UiButton.vue'
import ReportFigures from './ReportFigures.vue'

defineProps<{ run: Run; open: boolean; compareA: boolean; compareB: boolean }>()
defineEmits<{ toggle: [id: number]; compareA: [id: number]; compareB: [id: number] }>()
const labels = { expansion: '扩张', intensive: '集约', association: '关联' }
</script>

<template>
  <li class="report-run" :data-report-run="run.run_id">
    <div class="report-line">
      <div><p class="report-code">{{ labels[run.kind] }} / 运行 #{{ run.run_id }}</p><h3>{{ run.title }}</h3></div>
      <dl>
        <div><dt>资料快照</dt><dd>快照 #{{ run.snapshot_id }}</dd></div>
        <div><dt>边界版本</dt><dd>#{{ run.boundary_edition_id }}</dd></div>
        <div><dt>方法版本</dt><dd>{{ run.method_version }}</dd></div>
      </dl>
      <div class="report-actions">
        <UiButton data-action="compare-a" :aria-pressed="compareA" @click="$emit('compareA', run.run_id)">{{ compareA ? 'A 已选' : '设为 A' }}</UiButton>
        <UiButton data-action="compare-b" :aria-pressed="compareB" @click="$emit('compareB', run.run_id)">{{ compareB ? 'B 已选' : '设为 B' }}</UiButton>
        <UiButton data-action="report-details" :aria-expanded="open" :aria-controls="`report-detail-${run.run_id}`" @click="$emit('toggle', run.run_id)">
          {{ open ? '收起成果' : '查看成果' }}
        </UiButton>
      </div>
    </div>
    <section :id="`report-detail-${run.run_id}`" v-show="open" :aria-label="`运行 ${run.run_id} 的报告和导出`" class="report-detail">
      <template v-if="open">
        <header class="report-cover" data-report-cover>
          <p class="research-kicker">研究成果档案 / RUN #{{ run.run_id }}</p>
          <h4>{{ run.title }}</h4>
          <p class="report-cover-stamp">{{ labels[run.kind] }}研究 · 已发布成果</p>
          <dl>
            <div><dt>固定资料版本</dt><dd>快照 #{{ run.snapshot_id }}</dd></div>
            <div><dt>边界版本</dt><dd>#{{ run.boundary_edition_id }}</dd></div>
            <div><dt>方法版本</dt><dd>{{ run.method_version }}</dd></div>
            <div><dt>固定区县范围</dt><dd>{{ run.region_codes.length }} 县</dd></div>
            <div><dt>结果年份</dt><dd>{{ run.available_years.join(' / ') || '未公布' }}</dd></div>
          </dl>
        </header>
        <ul v-if="run.metrics.length" class="metric-list" aria-label="已发布指标">
          <li v-for="metric in run.metrics" :key="metric.key">{{ metric.label }}（{{ metric.unit }}）</li>
        </ul>
        <p v-if="run.artifacts.report" class="research-muted">原始报告记录所用口径、数据覆盖、缺测与排除原因。</p>
        <p v-else class="research-warning">没有登记报告。可打开同一运行核对结果与缺失说明。</p>
        <RouterLink :to="{ name: 'analysis', query: { run_id: run.run_id, snapshot_id: run.snapshot_id } }">打开固定运行与证据</RouterLink>
        <div class="research-actions report-links"><RouterLink :to="{ path: '/map', query: { run_id: run.run_id, snapshot_id: run.snapshot_id } }">打开固定成果地图</RouterLink>
          <span class="research-muted">已登记产物：{{ Object.keys(run.artifacts).filter(key => run.artifacts[key]).join(' / ') || '无' }}</span></div>
        <ReportFigures v-if="run.artifacts.charts" :run="run" />
        <p v-else class="research-muted">该运行没有登记图表。</p>
        <RunExports :key="run.run_id" :run="run" />
      </template>
    </section>
  </li>
</template>

<style scoped>
.report-run { border-top: 1px solid var(--line); padding-block: .95rem; }
.report-line { display: grid; grid-template-columns: minmax(9rem, 1fr) minmax(14rem, 1.3fr) auto; align-items: center; gap: .65rem 1rem; }
.report-actions { display: flex; align-items: center; gap: .35rem; flex-wrap: wrap; justify-content: flex-end; }
h3 { margin: .2rem 0 0; font-size: 1.02rem; color: var(--text-heading); overflow-wrap: anywhere; }
.report-code { margin: 0; font: .75rem var(--font-mono); color: var(--text-brand); }
dl { display: flex; gap: .75rem; flex-wrap: wrap; margin: 0; }
dt { color: var(--text-muted); font-size: .76rem; }
dd { margin: 0; font: .82rem/1.45 var(--font-mono); overflow-wrap: anywhere; }
.report-detail { padding: .6rem .85rem; margin-top: .65rem; background: var(--surface-field); border-radius: var(--radius-md); }
.report-cover {
  padding: clamp(1rem, 3vw, 2rem); border: 1px solid var(--line); border-inline-start: .24rem solid var(--brand-500);
  border-radius: var(--radius-sm); background: linear-gradient(115deg, var(--surface-card) 48%, var(--surface-selected));
}
.report-cover h4 { margin: .6rem 0 .3rem; color: var(--text-heading); font: 650 clamp(1.25rem, 2.6vw, 2rem)/1.36 var(--font-display); overflow-wrap: anywhere; }
.report-cover-stamp { margin: 0 0 1rem; color: var(--text-brand); font-size: .84rem; font-weight: 650; }
.report-cover dl { border-top: 1px solid var(--line); padding-top: .75rem; gap: .55rem clamp(.95rem, 2vw, 1.6rem); }
.metric-list { display: flex; flex-wrap: wrap; gap: .4rem; padding: 0; list-style: none; }
.metric-list li { padding: .24rem .5rem; background: var(--surface-inset); border-radius: var(--radius-sm); font-size: .8rem; }
@media (max-width: 50rem) { .report-line { grid-template-columns: minmax(0, 1fr); } .report-actions { justify-content: flex-start; } dl { grid-row: auto; grid-column: 1; } }
</style>
