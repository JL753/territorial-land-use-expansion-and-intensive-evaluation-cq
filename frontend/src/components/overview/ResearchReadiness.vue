<script setup lang="ts">
import { computed } from 'vue'
import { analysisApi, type RunKind } from '../../api/analysis'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import { useCatalogHeadStore } from '../../stores/catalogHead'

const catalog = useCatalogHeadStore()
const { data, loading, problem, reload } = useAnalysisQuery((signal) =>
  catalog.head ? analysisApi.availability(catalog.head.snapshot_id, signal) : null)
const labels: Record<RunKind, string> = {
  expansion: '建设用地扩张',
  intensive: '集约利用评价',
  association: '扩张与集约关联',
}
const current = computed(() => data.value?.snapshot_id === catalog.head?.snapshot_id ? data.value : null)
const templates = computed(() => current.value?.templates ?? [])
const summary = computed(() => current.value ? [
  { label: '行政边界版本', value: current.value.boundary_editions.length },
  { label: '土地覆盖产品', value: current.value.raster_products.length },
  { label: '统计面板年份', value: current.value.panel_years.length },
  { label: '可复用分析运行', value: current.value.runs.length },
] : [])
</script>

<template>
  <section class="readiness-panel" aria-labelledby="readiness-title" data-testid="research-readiness">
    <header class="readiness-heading">
      <div><p class="readiness-kicker">INPUT READINESS / SNAPSHOT CHECK</p>
        <h2 id="readiness-title">分析输入就绪度</h2>
        <p>按活动快照核对模板真实依赖；缺件会明确列出，不会用演示数据补齐。</p></div>
      <span v-if="current">快照 #{{ current.snapshot_id }}</span>
      <span v-else-if="loading" role="status">正在核验…</span>
      <button v-if="problem" type="button" @click="reload">重新核验</button>
    </header>
    <p v-if="problem" class="readiness-error" role="alert">{{ problem }}</p>
    <p v-else-if="!catalog.head" class="readiness-empty">正在读取活动资料快照。</p>
    <p v-else-if="loading && !current" class="readiness-empty" role="status">正在检查边界、栅格和统计面板…</p>
    <template v-else-if="current">
      <dl class="readiness-stats">
        <div v-for="item in summary" :key="item.label"><dt>{{ item.label }}</dt><dd>{{ item.value }}</dd></div>
      </dl>
      <div class="readiness-templates">
        <article v-for="item in templates" :key="item.kind" :data-ready="item.available" :data-template-readiness="item.kind">
          <div><span class="readiness-dot" aria-hidden="true"></span><h3>{{ labels[item.kind] }}</h3></div>
          <strong>{{ item.available ? '输入已满足' : '尚缺必要输入' }}</strong>
          <ul v-if="item.reasons.length"><li v-for="reason in item.reasons" :key="reason">{{ reason }}</li></ul>
          <p v-else>该模板当前快照依赖检查通过，可以进入分析实验室配置参数。</p>
        </article>
        <p v-if="!templates.length" class="readiness-empty">服务端尚未返回可用分析模板。</p>
      </div>
      <footer><RouterLink :to="{ path: '/data', query: { section: 'catalog' } }">补充或核对资料</RouterLink>
        <RouterLink to="/analysis">打开分析实验室 →</RouterLink></footer>
    </template>
  </section>
</template>

<style scoped>
.readiness-panel { display:grid; gap:.75rem; padding:1rem; border:1px solid var(--line); border-radius:var(--radius-lg); background:var(--surface-card); box-shadow:var(--shadow-card); }
.readiness-heading { display:flex; align-items:flex-start; justify-content:space-between; flex-wrap:wrap; gap:.5rem 1rem; }
.readiness-kicker { margin:0 0 .2rem; color:var(--text-brand); font:650 .65rem var(--font-mono); letter-spacing:.13em; }
.readiness-heading h2 { margin:0; color:var(--text-heading); font-size:1.05rem; }
.readiness-heading p:not(.readiness-kicker) { margin:.3rem 0 0; color:var(--text-muted); font-size:.78rem; line-height:1.55; }
.readiness-heading > span { color:var(--text-brand); font:.72rem var(--font-mono); }
.readiness-stats { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:.5rem; margin:0; }
.readiness-stats div { padding:.55rem .65rem; border:1px solid var(--line); border-radius:var(--radius-sm); background:var(--surface-field); min-width:0; }
.readiness-stats dt { color:var(--text-muted); font-size:.72rem; }
.readiness-stats dd { margin:.15rem 0 0; color:var(--text-heading); font-size:1.2rem; font-weight:750; font-variant-numeric:tabular-nums; }
.readiness-templates { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:.55rem; }
.readiness-templates article { min-width:0; padding:.7rem; border:1px solid var(--line); border-radius:var(--radius-md); background:var(--surface-field); }
.readiness-templates article[data-ready='true'] { border-top:2px solid var(--positive); }
.readiness-templates article[data-ready='false'] { border-top:2px solid var(--warning); }
.readiness-templates article > div { display:flex; align-items:center; gap:.45rem; }
.readiness-templates h3 { margin:0; font-size:.86rem; color:var(--text-heading); }
.readiness-dot { width:.48rem; height:.48rem; border-radius:50%; background:var(--warning); flex:0 0 auto; }
article[data-ready='true'] .readiness-dot { background:var(--positive); }
.readiness-templates strong { display:block; margin-top:.35rem; color:var(--text-body); font-size:.76rem; }
.readiness-templates ul { margin:.4rem 0 0; padding-left:1rem; color:var(--text-muted); font-size:.72rem; line-height:1.5; }
.readiness-templates p { margin:.4rem 0 0; color:var(--text-muted); font-size:.72rem; line-height:1.5; }
.readiness-panel footer { display:flex; justify-content:flex-end; flex-wrap:wrap; gap:.7rem 1rem; font-size:.8rem; font-weight:650; }
.readiness-empty { margin:0; color:var(--text-muted); font-size:.82rem; }
.readiness-error { margin:0; color:var(--danger); font-size:.82rem; }
@media(max-width:55rem) { .readiness-stats { grid-template-columns:repeat(2,minmax(0,1fr)); } .readiness-templates { grid-template-columns:1fr; } }
</style>
