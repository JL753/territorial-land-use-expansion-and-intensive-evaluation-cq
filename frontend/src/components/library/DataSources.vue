<script setup lang="ts">
import { computed, ref } from 'vue'
const query = ref('')
const category = ref('全部类型')
const sources = [
  { name: '时空数据云', short: 'GSCloud', category: '遥感与土地覆盖', href: 'https://www.gscloud.cn/', focus: '遥感影像与土地覆盖数据检索入口', tags: ['遥感', '土地覆盖'] },
  { name: '地理空间数据云', short: 'GeoData', category: '空间科学数据', href: 'https://www.geodata.cn/main/', focus: '地理空间科学数据集检索入口', tags: ['空间数据', '科学数据'] },
  { name: '国家青藏高原科学数据中心', short: 'TPDC', category: '专题科学数据', href: 'https://data.tpdc.ac.cn/login', focus: '专题科学数据检索入口，部分资源需登录或申请', tags: ['专题数据', '申请制资源'] },
  { name: '天地图目录', short: 'Tianditu', category: '地图与地理服务', href: 'https://mulu.tianditu.gov.cn/', focus: '地图服务与地理信息资源目录', tags: ['地图服务', '地理信息'] },
  { name: 'GISREAL', short: 'GISREAL', category: 'GIS 与遥感工具', href: 'https://www.gisreal.cn/', focus: 'GIS 与遥感相关资源检索入口', tags: ['GIS', '遥感'] },
  { name: 'Copernicus Data Space · DEM GLO-30', short: 'COP-DEM', category: '高程与地形', href: 'https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM', focus: '全球 30 m 数字表面模型（DSM）；下载需注册并遵守数据许可', tags: ['DEM', '30 m', 'DSM'] },
  { name: 'NASA Earthdata · SRTMGL1 V003', short: 'SRTM', category: '高程与地形', href: 'https://search.earthdata.nasa.gov/search?q=SRTM', focus: '全球约 30 m SRTM 高程产品；下载需要 Earthdata 登录', tags: ['DEM', '30 m', 'SRTM'] },
  { name: 'JAXA · ALOS AW3D30', short: 'AW3D30', category: '高程与地形', href: 'https://www.eorc.jaxa.jp/ALOS/en/aw3d30/data/index.htm', focus: '全球约 30 m ALOS 数字表面模型；需注册，按 JAXA 条款署名', tags: ['DEM', '30 m', 'DSM'] },
]
const categories = ['全部类型', ...new Set(sources.map((item) => item.category))]
const filtered = computed(() => sources.filter((item) => (category.value === '全部类型' || item.category === category.value)
  && `${item.name} ${item.short} ${item.focus} ${item.tags.join(' ')}`.toLocaleLowerCase().includes(query.value.trim().toLocaleLowerCase())))
const checks = ['数据年份与时间范围', '空间分辨率、坐标系和投影参数', '行政区划版本及六位区划代码', '分类编码、目标类别和 NoData 定义', '数据许可、引用要求与下载限制', '原始文件名、下载页面和文件 SHA-256']
</script>

<template>
  <section class="source-directory" aria-labelledby="source-directory-title">
    <header class="source-heading">
      <div><p class="source-kicker">DATA DISCOVERY / VERIFIED INPUTS</p><h2 id="source-directory-title">数据源检索目录</h2>
        <p>这些是外部数据平台入口。平台页面可用于检索和下载；系统不会仅凭链接自动抓取、授权或认定数据已经入库。</p></div>
      <span class="source-count">08 SOURCES</span>
    </header>
    <div class="source-filters" role="search" aria-label="筛选数据源">
      <label>检索平台 <input v-model="query" type="search" placeholder="输入平台、遥感、土地覆盖…" /></label>
      <label>数据类型 <select v-model="category"><option v-for="item in categories" :key="item">{{ item }}</option></select></label>
      <span role="status">显示 {{ filtered.length }} / {{ sources.length }} 个平台</span>
      <button v-if="query || category !== '全部类型'" type="button" @click="query = ''; category = '全部类型'">清除筛选</button>
    </div>
    <p v-if="!filtered.length" class="source-empty">没有匹配的数据平台，请调整关键词或类型。</p>
    <div class="source-grid">
      <article v-for="source in filtered" :key="source.short" class="source-card">
        <div class="source-card-top"><span>{{ source.short }}</span><div><i v-for="tag in source.tags" :key="tag">{{ tag }}</i></div></div>
        <h3>{{ source.name }}</h3><p>{{ source.focus }}</p>
        <a :href="source.href" target="_blank" rel="noopener noreferrer">{{ source.name }} 官方入口 <span aria-hidden="true">↗</span></a>
      </article>
    </div>
    <section class="source-checklist" aria-labelledby="source-check-title">
      <h3 id="source-check-title">下载前核验清单</h3>
      <ul><li v-for="item in checks" :key="item">{{ item }}</li></ul>
      <p>CLCD 等土地覆盖产品中的不透水面类别只能按产品分类字典解释为研究代理，不应直接写成法定建设用地。不同产品的类别编码不可互相套用。</p>
    </section>
    <div class="source-footer"><span>下载完成后</span><RouterLink to="/data">返回导入与任务 →</RouterLink></div>
  </section>
</template>

<style scoped>
.source-directory { display:grid; gap:1rem; }
.source-heading { display:flex; align-items:flex-start; justify-content:space-between; gap:1rem; }
.source-kicker { margin:0 0 .25rem; color:var(--text-brand); font:650 .68rem var(--font-mono); letter-spacing:.13em; }
.source-heading h2 { margin:0; font-size:1.2rem; }
.source-heading p:not(.source-kicker) { max-width:62ch; margin:.4rem 0 0; color:var(--text-muted); font-size:.86rem; line-height:1.65; }
.source-count { flex:0 0 auto; padding:.35rem .55rem; border:1px solid var(--line); border-radius:999px; color:var(--text-brand); font: .7rem var(--font-mono); }
.source-filters { display:flex; align-items:end; flex-wrap:wrap; gap:.6rem; padding:.75rem; border:1px solid var(--line); border-radius:var(--radius-md); background:var(--surface-field); }
.source-filters label { display:grid; gap:.25rem; min-width:min(100%,13rem); color:var(--text-muted); font-size:.76rem; }
.source-filters input, .source-filters select { min-height:2.35rem; }
.source-filters span { color:var(--text-muted); font-size:.76rem; }
.source-filters button { border:1px solid var(--line); border-radius:var(--radius-sm); padding:.45rem .65rem; background:var(--surface-card); color:var(--text-body); cursor:pointer; }
.source-empty { margin:0; padding:.8rem; color:var(--text-muted); }
.source-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,15rem),1fr)); gap:.7rem; }
.source-card { display:grid; align-content:start; gap:.55rem; min-width:0; padding:1rem; border:1px solid var(--line); border-radius:var(--radius-md); background:var(--surface-field); }
.source-card-top { display:flex; justify-content:space-between; align-items:center; gap:.4rem; color:var(--text-brand); font: .7rem var(--font-mono); }
.source-card-top div { display:flex; flex-wrap:wrap; gap:.25rem; }
.source-card-top i { padding:.12rem .35rem; border-radius:999px; background:var(--surface-selected); color:var(--text-muted); font:normal .65rem var(--font-body); }
.source-card h3 { margin:0; font-size:.98rem; }
.source-card p { min-height:2.8em; margin:0; color:var(--text-muted); font-size:.82rem; line-height:1.6; }
.source-card a { width:fit-content; font-size:.82rem; font-weight:650; }
.source-checklist { padding:1rem; border:1px solid var(--line); border-radius:var(--radius-md); background:var(--surface-card); }
.source-checklist h3 { margin:0 0 .55rem; font-size:.95rem; }
.source-checklist ul { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,15rem),1fr)); gap:.45rem .9rem; margin:0; padding-left:1.2rem; color:var(--text-body); font-size:.83rem; }
.source-checklist p { margin:.8rem 0 0; color:var(--text-muted); font-size:.8rem; line-height:1.6; }
.source-footer { display:flex; align-items:center; justify-content:space-between; gap:.8rem; padding-top:.7rem; border-top:1px solid var(--line); font-size:.85rem; }
.source-footer span { color:var(--text-muted); }
@media (max-width:40rem) { .source-heading { flex-direction:column; } .source-count { align-self:flex-start; } }
</style>
