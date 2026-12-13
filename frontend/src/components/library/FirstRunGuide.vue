<script setup lang="ts">
defineEmits<{ start: [] }>()
const steps = [
  { number: '01', title: '行政边界', detail: '先准备县级行政边界 GeoJSON 或同名 Shapefile ZIP。核对六位区划代码、区县名称、坐标系与区划年代。' },
  { number: '02', title: '分类栅格', detail: '准备 GeoTIFF 土地覆盖产品。按原产品字典填写年份、类别名称、目标类别与 NoData；不要默认所有产品都以类别 8 表示建设用地。' },
  { number: '03', title: '统计面板', detail: '准备 CSV / XLSX，至少包含行政区划代码、年份和要使用的指标。每个面板必须关联匹配的边界版本，并明确单位、价格和人口口径。' },
]
</script>

<template>
  <section class="first-run" aria-labelledby="first-run-title">
    <div class="first-run-heading"><div><p class="first-run-kicker">FIRST DATASET / SETUP GUIDE</p>
      <h2 id="first-run-title">先建立第一套可复算资料</h2>
      <p>当前资料库还是初始空快照。完成原件归档、口径声明和质检后，系统才会显示可用数据与分析模板。</p></div><span>READY WHEN VERIFIED</span></div>
    <ol class="first-run-steps">
      <li v-for="step in steps" :key="step.number"><b>{{ step.number }}</b><div><h3>{{ step.title }}</h3><p>{{ step.detail }}</p></div></li>
    </ol>
    <div class="first-run-actions">
      <button type="button" class="first-run-primary" @click="$emit('start')">选择文件开始入库 ↓</button>
      <a href="/templates/county-panel-template.csv" download>下载县级统计面板 CSV 模板</a>
      <RouterLink :to="{ path: '/data', query: { section: 'sources' } }">打开数据源检索目录 ↗</RouterLink>
    </div>
    <p class="first-run-note">说明：空白模板只提供字段结构，不含示例数值。不要将演示或合成数据当作真实研究数据导入。</p>
  </section>
</template>

<style scoped>
.first-run { display:grid; gap:.8rem; padding:clamp(.9rem,2vw,1.25rem); border:1px solid var(--line); border-top:3px solid var(--brand-500); border-radius:var(--radius-lg); background:linear-gradient(125deg,var(--surface-card),var(--surface-field)); box-shadow:var(--shadow-card); }
.first-run-heading { display:flex; justify-content:space-between; align-items:flex-start; gap:1rem; }
.first-run-kicker { margin:0 0 .25rem; color:var(--text-brand); font:650 .66rem var(--font-mono); letter-spacing:.13em; }
.first-run-heading h2 { margin:0; font-size:1.12rem; }
.first-run-heading p:not(.first-run-kicker) { margin:.35rem 0 0; max-width:68ch; color:var(--text-muted); font-size:.84rem; line-height:1.65; }
.first-run-heading > span { flex:0 0 auto; color:var(--text-muted); font:.65rem var(--font-mono); }
.first-run-steps { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:.6rem; margin:0; padding:0; list-style:none; }
.first-run-steps li { display:flex; gap:.6rem; min-width:0; padding:.75rem; border:1px solid var(--line); border-radius:var(--radius-md); background:var(--surface-card); }
.first-run-steps b { color:var(--text-brand); font:700 .8rem var(--font-mono); }
.first-run-steps h3 { margin:0; font-size:.87rem; }
.first-run-steps p { margin:.3rem 0 0; color:var(--text-muted); font-size:.76rem; line-height:1.55; }
.first-run-actions { display:flex; flex-wrap:wrap; align-items:center; gap:.55rem 1rem; }
.first-run-actions a { font-size:.82rem; }
.first-run-primary { border:1px solid var(--brand-500); border-radius:var(--radius-sm); padding:.55rem .8rem; background:var(--brand-500); color:var(--text-on-brand); font-weight:700; cursor:pointer; }
.first-run-primary:hover { filter:brightness(1.04); }
.first-run-note { margin:0; color:var(--text-muted); font-size:.74rem; }
@media (max-width:58rem) { .first-run-steps { grid-template-columns:1fr; } }
@media (max-width:40rem) { .first-run-heading { flex-direction:column; } .first-run-heading > span { display:none; } }
</style>
