<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { requestJson } from '../../api/http'

type Area = { properties: { gb: string; name: string }; geometry: { coordinates: [number, number][][][] } }
type Stats = { total: number; counts: Record<string, number> }
type Snapshot = {
  features: Area[]
  scenes: { name: string; stats: Record<string, Stats> }[]
  files: { 来源: string; 字节: string; 备注: string; SHA256: string }[]
}
const data = ref<Snapshot>()
const selected = ref('156500229')
const scene = ref(1)
const code = ref('0')
const search = ref('')
const failed = ref(false)
onMounted(async () => {
  try { data.value = await requestJson<Snapshot>('/library/local-geo/snapshot') }
  catch { failed.value = true }
})
const areas = computed(() => data.value?.features.map(({properties, geometry}) => ({
  ...properties,
  path: geometry.coordinates.flat().map(ring => 'M' + ring.map(([x,y]) =>
    ((x-105)*86).toFixed(2) + ',' + ((32.3-y)*100).toFixed(2)).join('L') + 'Z').join(''),
})) ?? [])
const stats = computed(() => data.value?.scenes[scene.value]?.stats ?? {})
const current = computed(() => stats.value[selected.value])
const codes = computed(() => [...new Set(Object.values(stats.value).flatMap(s => Object.keys(s.counts)))].sort())
const share = (gb: string) => {
  const s = stats.value[gb]
  return s?.total ? (s.counts[code.value] ?? 0) / s.total : 0
}
const peak = computed(() => Math.max(0.000001,...areas.value.map(a => share(a.gb))))
const files = computed(() => data.value?.files.filter(f => f.来源.toLowerCase().includes(search.value.trim().toLowerCase())))
const label = (key: string) => key === '0' ? '无数据或影像外' : '分类码 ' + key
</script>

<template>
  <section class="library-panel geo">
    <p v-if="failed" role="alert">本地快照不可用，请检查登录状态及本机盘点文件。</p>
    <p v-else-if="!data">正在读取本地快照…</p>
    <template v-else>
      <h2>重庆区县 · 栅格覆盖核验</h2>
      <p>37 个区县含两江新区，与项目 38 区县口径不同。分幅名中的年份未经核实，分类码仅用于检查像元分布。</p>
      <div class="controls">
        <label>来源分幅 <select v-model="scene"><option v-for="(s,i) in data.scenes" :key="s.name" :value="i">{{ s.name }}</option></select></label>
        <label>地图指标 <select v-model="code"><option v-for="k in codes" :key="k" :value="k">{{ label(k) }}</option></select></label>
      </div>
      <div class="split">
        <figure>
          <svg viewBox="0 0 480 430" role="img" aria-label="重庆区县像元占比分布，可通过旁边的区县菜单选择">
            <path v-for="a in areas" :key="a.gb" :d="a.path" fill-rule="evenodd"
              :fill="'hsl(174 55% ' + (92-67*share(a.gb)/peak) + '%)'"
              :stroke="selected === a.gb ? '#d55a11' : '#527b78'" :stroke-width="selected === a.gb ? 3 : 0.7"
              @click="selected = a.gb"><title>{{ a.name }} · {{ (100*share(a.gb)).toFixed(2) }}%</title></path>
          </svg>
          <figcaption>0% <i></i> {{ (peak*100).toFixed(2) }}% · {{ label(code) }}占比</figcaption>
        </figure>
        <div v-if="current">
          <label>区县 <select v-model="selected"><option v-for="a in areas" :key="a.gb" :value="a.gb">{{ a.name }} · {{ a.gb.slice(3) }}</option></select></label>
          <h3>{{ (share(selected)*100).toFixed(2) }}% · {{ label(code) }}</h3>
          <p>边界内共 {{ current.total.toLocaleString() }} 个像元</p>
          <div v-for="k in codes" :key="k" class="row">
            <span>{{ label(k) }}</span><b>{{ (current.counts[k] ?? 0).toLocaleString() }}</b>
          </div>
          <p>按原始 30 米网格的像元中心归属统计。分母包含无数据和影像外像元。地图为区县示意图，色阶随指标更新。</p>
        </div>
      </div>
      <h3>原始文件 · {{ data.files.length }} 件</h3>
      <div class="controls">
        <input v-model="search" type="search" aria-label="筛选原始文件" placeholder="按文件名筛选">
        <a href="/api/v1/library/local-geo/index" download>下载完整索引 CSV</a>
        <a href="/api/v1/library/local-geo/report" download>下载盘点报告</a>
      </div>
      <div class="list">
        <div class="row" v-for="f in files" :key="f.来源">
          <span :title="f.SHA256">{{ f.来源 }} {{ f.备注 }}</span><b>{{ (+f.字节/1048576).toFixed(2) }} MiB</b>
        </div>
        <p v-if="!files?.length">未找到匹配的文件</p>
      </div>
    </template>
  </section>
</template>

<style scoped>
.geo { min-width:0; font-size:.92rem }
.controls,.row { display:flex; align-items:center; gap:1rem; flex-wrap:wrap; margin:.6rem 0 }
.controls label,select,input { max-width:100%; min-width:0 }
select,input { padding:.5rem; color:inherit; background:var(--surface-selected); border:1px solid #819995; border-radius:5px }
a { color:var(--text-brand); text-decoration:underline }
.split { display:grid; grid-template-columns:1.35fr 1fr; gap:1.4rem; margin:1rem 0 }
figure { margin:0; background:#f2f7f6; color:#244946; text-align:center; padding:1rem; border-radius:10px }
svg { width:100%; max-height:420px }
path { cursor:pointer }
path:hover { stroke:#d55a11; stroke-width:2 }
i { display:inline-block; width:30%; height:9px; background:linear-gradient(90deg,hsl(174 55% 92%),hsl(174 55% 25%)) }
.geo h3 { margin-top:1.2rem }
.list { max-height:320px; overflow:auto }
.row { justify-content:space-between; padding:.3rem; border-bottom:1px solid #829c992e; overflow-wrap:anywhere; font-variant-numeric:tabular-nums }
@media(max-width:800px){ .split { grid-template-columns:1fr } }
</style>
