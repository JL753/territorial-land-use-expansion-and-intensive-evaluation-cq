<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { analysisApi, type Run } from '../../api/analysis'
import { metricYears } from '../../stores/selection'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import { defaultMetric, observations, project } from './projection'
import LiveMap from './LiveMap.vue'

const props=defineProps<{run:Run; mode:'map'|'analysis'|'report'; metric?:string|null; year?:number|null}>()
const opened=ref(false)
const key=ref('')
const year=ref(0)
const left=ref(0)
const split=ref(50)
const selected=ref('')
const limit=ref<number|string>(0)
const otherId=ref(0)
const page=ref(1)
const fields=computed(()=>props.run.metrics.filter(m=>metricYears(props.run,m).length))
const field=computed(()=>fields.value.find(m=>m.key===key.value))
const years=computed(()=>metricYears(props.run,field.value))
const format=new Intl.NumberFormat('zh-CN',{maximumFractionDigits:5})
const title=computed(()=>[field.value?.label,field.value?.unit,year.value+' 年','运行 #'+props.run.run_id,'快照 #'+props.run.snapshot_id].join(' · '))
watch(()=>[props.run.run_id,props.metric,props.year],()=>{
  const preferred=props.mode==='analysis'?'net_area_km2':props.metric
  key.value=fields.value.find(m=>m.key===preferred)?.key ?? defaultMetric(props.run)?.key ?? ''
  year.value=years.value.find(y=>y===props.year) ?? years.value.at(-1) ?? 0
},{immediate:true})
watch(key,()=>{
  if(!years.value.includes(year.value))year.value=years.value.at(-1)??0
  left.value=0; selected.value=''; otherId.value=0
  limit.value=key.value==='net_area_km2'?1:0
},{immediate:true})
watch(year,()=>{if(left.value===year.value)left.value=0;otherId.value=0;selected.value=''})
const current=useAnalysisQuery(signal=>opened.value && field.value && year.value
  ? project(props.run,key.value,year.value,signal):null)
const earlier=useAnalysisQuery(signal=>opened.value && left.value && left.value!==year.value
  ? project(props.run,key.value,left.value,signal):null)
const rows=computed(()=>observations(current.data.value??[]))
const hits=computed(()=>rows.value.filter(r=>limit.value!=='' && Number(limit.value)>=0 && Math.abs(r.value)>=Number(limit.value))
  .sort((a,b)=>Math.abs(b.value)-Math.abs(a.value)))
const history=useAnalysisQuery(signal=>opened.value && props.mode==='report'
  ? analysisApi.list({status:'succeeded',page:page.value},signal):null)
const other=computed(()=>history.data.value?.results.find(r=>r.run_id===otherId.value))
const compatible=computed(()=>{
  const r=other.value
  return r && r.kind===props.run.kind && r.boundary_edition_id===props.run.boundary_edition_id &&
    r.method_version===props.run.method_version &&
    r.metrics.some(m=>m.key===key.value && m.unit===field.value?.unit && m.years.includes(year.value))
})
const comparison=useAnalysisQuery(signal=>compatible.value && other.value
  ? project(other.value,key.value,year.value,signal):null)
const matched=computed(()=>{
  const index=new Map(observations(comparison.data.value??[]).map(r=>[r.region_code,r]))
  return rows.value.flatMap(r=>{
    const b=index.get(r.region_code)
    return b && b.start_year===r.start_year && b.unit===r.unit ? [{...r,other:b.value,difference:r.value-b.value}]:[]
  }).sort((a,b)=>Math.abs(b.difference)-Math.abs(a.difference))
})
const problem=computed(()=>[current,earlier,history,comparison].find(s=>s.problem.value)?.problem.value)
const busy=computed(()=>[current,earlier,history,comparison].some(s=>s.loading.value))
function retry(){for(const q of [current,earlier,history,comparison])if(q.problem.value)q.reload()}
</script>
<template>
  <details v-if="fields.length" class="live-tools" @toggle="opened=($event.target as HTMLDetailsElement).open">
    <summary>{{ mode==='map'?'卷帘对比与专题图':mode==='analysis'?'监测预警 · 区县阈值筛查':'运行对比与 SVG 导出' }}</summary>
    <div v-if="opened" class="body">
      <div class="options">
        <label>指标 <select v-model="key" aria-label="专题指标">
          <option v-for="m in fields" :key="m.key" :value="m.key">{{ m.label }}（{{ m.unit }}）</option>
        </select></label>
        <label>当前期次 <select v-model.number="year" aria-label="专题年份"><option v-for="y in years" :key="y" :value="y">{{ y }}</option></select></label>
        <label v-if="mode!=='analysis'">左侧对照 <select v-model.number="left" aria-label="卷帘对照年份">
          <option :value="0">单期地图</option><option v-for="y in years.filter(v=>v!==year)" :key="y" :value="y">{{ y }}</option>
        </select></label>
        <label v-else>绝对值 ≥ <input v-model.number="limit" aria-label="预警阈值" type="number" min="0" step="any"> {{ field?.unit }}</label>
      </div>
      <p v-if="mode!=='analysis' && years.length<2">此指标只有一期数据。选择多期指标可打开卷帘。</p>
      <p v-if="problem" role="alert">{{ problem }} <button @click="retry">重试</button></p>
      <p v-if="busy" role="status">正在核对已发布区县数据…</p>
      <template v-if="current.data.value && !rows.length"><p>本期没有有效区县值。</p></template>
      <template v-else-if="current.data.value && rows.length">
        <div v-if="mode==='analysis'">
          <p v-if="limit==='' || Number(limit)<0">请输入非负阈值。</p>
          <template v-else>
            <strong>{{ hits.length }} / {{ rows.length }} 个有效区县达到阈值</strong>
            <p>采用所选运行的实际数值，按绝对值从高到低排列。仅供复核，不代表违法用地。</p>
            <div class="scroll">
              <RouterLink v-for="r in hits" :key="r.region_code" :to="{path:'/map',query:{snapshot_id:run.snapshot_id,run_id:run.run_id,metric:key,year,region_code:r.region_code}}">
                {{ r.name }}　{{ format.format(r.value) }} {{ r.unit }}　↗
              </RouterLink>
            </div>
          </template>
        </div>
        <template v-else>
          <label v-if="left && earlier.data.value" class="slider">{{ left }} 年
            <input v-model.number="split" aria-label="当前资料库卷帘位置" type="range" min="2" max="98">
            {{ year }} 年
          </label>
          <LiveMap v-if="!left || earlier.data.value" :pages="current.data.value" :before="earlier.data.value ?? undefined"
            :split="split" :title="title" :left-title="left?left+' 年':undefined" :selected="selected" exportable @select="selected=$event"/>
        </template>
      </template>
      <template v-if="mode==='report' && history.data.value">
        <div class="options"><label>对照运行 <select v-model.number="otherId" aria-label="对照运行">
          <option :value="0">请选择其他已发布运行</option>
          <option v-for="r in history.data.value.results.filter(v=>v.run_id!==run.run_id)" :key="r.run_id" :value="r.run_id">#{{ r.run_id }} · {{ r.title }}</option>
        </select></label>
        <button :disabled="page===1" @click="page--;otherId=0">上页</button>
        <button :disabled="!history.data.value.next" @click="page++;otherId=0">下页</button></div>
        <template v-if="other">
          <p>对照快照 #{{ other.snapshot_id }} · 边界 #{{ other.boundary_edition_id }} · {{ other.method_version }} · {{ other.region_codes.length }} 个区县 · {{ other.available_years.join(' / ') }}</p>
          <details><summary>核对运行参数</summary><pre>当前 {{ JSON.stringify(run.parameters,null,2) }}
对照 {{ JSON.stringify(other.parameters,null,2) }}</pre></details>
          <p v-if="!compatible">类型、边界、方法、指标、单位或期次不一致，仅展示参数。</p>
          <template v-else-if="comparison.data.value && current.data.value">
            <p>{{ matched.length }} 个同区县、同区间有效样本。差值为当前减对照，解释前请核实输入产品和权重口径。</p>
            <div class="scroll"><table><thead><tr><th>区县</th><th>当前</th><th>对照</th><th>差值</th></tr></thead>
              <tbody><tr v-for="r in matched" :key="r.region_code"><td>{{ r.name }}</td><td>{{ format.format(r.value) }}</td><td>{{ format.format(r.other) }}</td><td>{{ format.format(r.difference) }}</td></tr></tbody>
            </table></div>
          </template>
        </template>
      </template>
    </div>
  </details>
</template>
<style scoped>
.live-tools{border:1px solid var(--line);border-radius:12px;margin:.8rem 0;background:var(--surface-card);padding:.9rem 1rem;min-width:0}
summary{cursor:pointer;font-weight:650;color:var(--text-brand)}.body{display:grid;grid-template-columns:minmax(0,1fr);gap:.85rem;margin-top:1rem}
.options,.slider{display:flex;align-items:center;flex-wrap:wrap;gap:.7rem}.slider input{flex:1;min-width:5rem}
label,select{max-width:100%}select,input,button{border-radius:7px;padding:.43rem;color:var(--text-body);background:var(--surface-field);border:1px solid var(--line)}
p{font-size:.88rem;color:var(--text-muted);margin:.55rem 0}.scroll,pre{overflow:auto;max-height:19rem}
a{display:block;padding:.55rem;color:var(--text-brand);border-bottom:1px solid var(--line)}
table{width:100%;text-align:left}td,th{padding:.45rem}
</style>
