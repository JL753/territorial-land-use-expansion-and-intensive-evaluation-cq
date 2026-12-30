<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { Run } from '../../api/analysis'
import { metricYears, selectionQuery, useSelectionStore } from '../../stores/selection'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import LiveMap from './LiveMap.vue'
import IndicatorBoard from './IndicatorBoard.vue'
import { liveIndicators } from './indicators'
import { changeFence, defaultMetric, observations, orderRows, project, rankingIntent, rankingMetric } from './projection'

const props = defineProps<{run: Run; assistant?: boolean}>()
const router = useRouter()
const selection = useSelectionStore()
const metric = ref('')
const year = ref<number>()
const field = computed(() => props.run.metrics.find(m => m.key === metric.value))
const years = computed(() => metricYears(props.run,field.value))
const query = ref('')
const request = ref('')
const selected = ref<string>()
const format = new Intl.NumberFormat('zh-CN',{maximumFractionDigits:4})
watch(() => props.run, run => {
  const pinned = run.run_id === selection.runId && selection.snapshotId === run.snapshot_id
  metric.value = (pinned && run.metrics.find(m => m.key === selection.metric && m.years.length)?.key) || defaultMetric(run)?.key || ''
  year.value = pinned && selection.year && years.value.includes(selection.year) ? selection.year : years.value.at(-1)
  selected.value = pinned ? selection.regionCode ?? undefined : undefined
  request.value = query.value = ''
}, {immediate:true})
watch(metric, () => {
  if (!years.value.includes(year.value ?? -1)) year.value = years.value.at(-1)
})
watch([metric, year], () => { request.value = query.value = ''; selected.value = undefined })
const {data:pages,loading,problem,reload} = useAnalysisQuery(signal =>
  props.run.status === 'succeeded' && field.value && year.value && years.value.includes(year.value)
    ? project(props.run, metric.value, year.value, signal) : null)
const data = computed(() => pages.value ? observations(pages.value) : [])
const comparing=ref(false)
const comparison=useAnalysisQuery(signal=>{
  if(!comparing.value||props.assistant||!field.value||!pages.value||!data.value.length)return null
  const names:Record<string,string>={}
  for(const page of pages.value)for(const {properties:r} of page.features)names[r.region_code]=r.name
  return liveIndicators(props.run,field.value,names,signal)
})
const direction = computed(() => request.value ? rankingIntent(request.value)
  : {ascending:metric.value.endsWith('_rank'),limit:5})
async function rank(){
  const q=query.value.trim()
  const wanted=rankingMetric(q)
  const candidate=props.run.metrics.find(m=>m.key===wanted && m.years.length)
  if(candidate)metric.value=candidate.key
  const requested=q.match(/(?:19|20)\d{2}/g)
  if(requested?.length===1 && years.value.includes(Number(requested[0])))year.value=Number(requested[0])
  await nextTick()
  query.value=request.value=q
}
const invalid = computed(() => {
  if (!request.value) return false
  const q = request.value
  const mentioned = q.match(/(?:19|20)\d{2}/g) ?? []
  return !direction.value || mentioned.some(y => Number(y) !== year.value)
    || Boolean(rankingMetric(q) && rankingMetric(q)!==metric.value)
    || (direction.value?.offset != null && direction.value.limit>data.value.length)
    || /[\u4e00-\u9fa5]{2}(区|县)(?![县域])/.test(q.replaceAll('区县',''))
    || /增速|人口|经济|天气|GDP|预测|为什么|原因|比较|对比/i.test(q)
})
const ranked = computed(() => direction.value && !invalid.value
  ? orderRows(data.value ?? [],direction.value.ascending).slice(direction.value.offset??0,direction.value.limit) : [])
const total = computed(() => ['target_area_km2','net_area_km2','gain_area_km2','loss_area_km2'].includes(metric.value)
  && data.value?.length ? data.value.reduce((sum,r)=>sum+r.value,0) : null)
const screeningYear=computed(()=>props.assistant?undefined:
  metricYears(props.run,props.run.metrics.find(m=>m.key==='net_area_km2')).at(-1))
const screen=useAnalysisQuery(signal=>props.run.kind==='expansion' && screeningYear.value &&
  props.run.metrics.some(m=>m.key==='net_area_km2') &&
  (metric.value!=='net_area_km2'||year.value!==screeningYear.value)
    ?project(props.run,'net_area_km2',screeningYear.value,signal):null)
const screening=computed(()=>{
  if(!screeningYear.value || props.run.kind!=='expansion')return null
  const values=metric.value==='net_area_km2' && year.value===screeningYear.value ? data.value :
    screen.data.value ? observations(screen.data.value) : []
  if(!values.length)return null
  const fence=changeFence(values.map(r=>r.value))
  const flagged=fence?values.filter(r=>r.value<fence.low||r.value>fence.high):[]
  return {fence,flagged,count:values.length}
})
const finding = computed(()=>{
  if(!data.value.length || props.assistant)return ''
  const sorted=orderRows(data.value,metric.value.endsWith('_rank'))
  const first=sorted[0]!
  const ties=sorted.filter(r=>r.value===first.value)
  const top=ties.length===1?first.name:ties.length===sorted.length?'全部有效区县':first.name+'等 '+ties.length+' 个区县'
  const prefix=year.value+' 年，'+top+'的'+field.value?.label+
    (ties.length===sorted.length?'相同':metric.value.endsWith('_rank')?'排名靠前':'最高')+'，为 '+format.format(first.value)+' '+first.unit+'。'
  if(metric.value!=='net_area_km2')return prefix+'有效样本覆盖 '+sorted.length+' / '+props.run.region_codes.length+' 个区县。'
  const up=sorted.filter(r=>r.value>0).length
  const down=sorted.filter(r=>r.value<0).length
  return prefix+'本期净增加 '+up+' 个区县，净减少 '+down+' 个，持平 '+(sorted.length-up-down)+' 个。'
})
const max = computed(() => Math.max(0.0000001,...ranked.value.map(r=>Math.abs(r.value))))
function focus() {
  selection.applyRun(props.run,{year:year.value ?? null,metric:metric.value,regionCode:selected.value ?? null})
}
watch([year, metric, selected], () => { if (!props.assistant) focus() }, {immediate:true})
function visit(path:string, regionCode = selected.value ?? null) {
  if (!selection.applyRun(props.run,{year:year.value ?? null,metric:metric.value,regionCode})) return
  const query = path === '/assistant' ? {} : path === '/reports'
    ? {run_id:props.run.run_id,snapshot_id:props.run.snapshot_id}
    : selectionQuery(selection.state)
  void router.push({path,query})
}
</script>
<template>
  <section class="run-focus" aria-label="本次运行区县数据">
    <div class="controls">
      <strong>{{ assistant ? '渝见 · 数据直查' : '区县分布' }}</strong>
      <select v-model="metric" aria-label="直查指标">
        <option v-for="m in run.metrics.filter(v=>v.years.length)" :key="m.key" :value="m.key">{{ m.label }}</option>
      </select>
      <select v-model.number="year" aria-label="直查年份"><option v-for="y in years" :key="y" :value="y">{{ y }}</option></select>
      <select v-if="data?.length" v-model="selected" aria-label="直查区县">
        <option :value="undefined">全部有效区县</option>
        <option v-for="d in data" :key="d.region_code" :value="d.region_code">{{ d.name }} · {{ format.format(d.value) }}</option>
      </select>
      <button v-if="!assistant && data.length" :aria-expanded="comparing" @click="comparing=!comparing">
        {{comparing?'收起区县对比':'多区县对比与下载'}}
      </button>
    </div>
    <div v-if="comparing && !assistant">
      <IndicatorBoard v-if="comparison.data.value" :key="run.run_id+'-'+metric+'-'+year" :data="comparison.data.value" :initial-code="selected" :initial-year="year" />
      <p v-else-if="comparison.problem.value" role="alert">对比数据未完整读取。<button @click="comparison.reload">重新读取</button></p>
      <p v-else-if="comparison.loading.value" role="status">读取本次运行的可比时段…</p>
    </div>
    <p v-if="screen.problem.value" role="status">自动筛查暂时不可用。<button @click="screen.reload">重试筛查</button></p>
    <details v-if="screening" class="finding" :open="screening.flagged.length>0">
      <summary>自动筛查 · {{ screeningYear }} 年净变化 · {{ screening.fence?screening.flagged.length+' 个区县待核对':'有效区县不足 8 个' }}</summary>
      <template v-if="screening.fence">
        <p>本次运行末期 {{ screening.count }} 个区县。按四分位距的 1.5 倍筛查，参考区间 {{ format.format(screening.fence.low) }} 至 {{ format.format(screening.fence.high) }} km²。超出范围仅提示统计异常。</p>
        <RouterLink v-for="r in screening.flagged" :key="r.region_code" class="outlier"
          :to="{path:'/map',query:{snapshot_id:run.snapshot_id,run_id:run.run_id,year:screeningYear,metric:'net_area_km2',region_code:r.region_code}}">
          {{ r.name }}　{{ format.format(r.value) }} km² ↗
        </RouterLink>
      </template>
      <p v-else>小样本不做自动异常判定，可在研究分析中按手动阈值复核。</p>
    </details>
    <div v-if="finding" class="finding" aria-live="polite"><strong>研究发现</strong>　{{ finding }}</div>
    <div :class="{'map-pair':!assistant && data.length}">
    <LiveMap v-if="!assistant && data.length && pages" :pages="pages" :selected="selected" :title="(field?.label || '')+' · '+year+' 年'" @select="selected=$event" />
    <div class="measure">
    <p class="basis">快照 #{{ run.snapshot_id }}　/　运行 #{{ run.run_id }}　/　{{ run.title }}　/　{{ run.method_version }}</p>
    <p v-if="problem" role="alert">{{ problem }} <button @click="reload">重试</button></p>
    <p v-else-if="loading" role="status">读取已发布结果…</p>
    <p v-else-if="!data?.length">该范围暂无有效结果。</p>
    <template v-else>
      <form v-if="assistant" class="controls" @submit.prevent="rank">
        <input v-model="query" aria-label="询问当前指标的区县排序" placeholder="查询上方指标，例如倒数三位、前五名" maxlength="150">
        <button>查询排名</button>
      </form>
      <p v-if="invalid" role="alert">请先选定指标和年份，再输入“最高三个”或“倒数三位”等单一排序条件。</p>
      <template v-else>
        <p aria-live="polite">{{ year }} 年 · {{ field?.label }} · {{ data.length }} 个有效区县
          <template v-if="total!==null"> · 有效值合计 {{ format.format(total) }} {{ field?.unit }}</template>
          · {{ direction?.ascending ? '由小到大' : '由大到小' }} {{ direction?.offset!=null?'第 '+direction.limit+' 名':ranked.length+' 项' }}
        </p>
        <button v-for="r in ranked" :key="r.region_code" class="bar" @click="visit('/map',r.region_code)">
          <span>{{ r.name }}</span><i><b :style="{width:Math.abs(r.value)/max*100+'%'}"></b></i>
          <strong>{{ format.format(r.value) }} {{ r.unit }}</strong>
        </button>
      </template>
    </template>
    <div class="controls actions">
      <button @click="visit('/map')">查看专题地图</button><button @click="visit('/analysis')">核查证据与复算</button>
      <button v-if="!assistant" @click="visit('/assistant')">问问渝见</button><button @click="visit('/reports')">导出本次成果</button>
    </div>
    </div></div>
  </section>
</template>
<style scoped>
.outlier{display:inline-block;margin:.4rem .9rem .4rem 0;color:var(--text-brand)}
.finding summary{cursor:pointer}
.finding{padding:.8rem 1rem;margin:.8rem 0;line-height:1.8;border-left:3px solid var(--brand-500);background:var(--surface-selected);border-radius:.45rem;font-size:.9rem}
.map-pair{display:grid;grid-template-columns:1.05fr 1fr;gap:1.4rem;margin-top:1rem;align-items:center}.measure{min-width:0}
@media(max-width:68rem){.map-pair{grid-template-columns:minmax(0,1fr)}}
.run-focus{border:1px solid var(--line);background:var(--surface-card);padding:1rem;border-radius:var(--radius-lg);min-width:0}
.controls,.bar{display:flex;align-items:center;flex-wrap:wrap;gap:.55rem}
.controls strong{margin-right:auto;font-size:1.1rem}
.basis,p{font-size:.86rem;color:var(--text-muted);line-height:1.65;overflow-wrap:anywhere}
button,select,input{font:inherit;cursor:pointer;border:1px solid var(--line);border-radius:9px;background:var(--surface-field);color:var(--text-body);max-width:100%;padding:.55rem .75rem}
input{flex:1 1 15rem;cursor:text}
.bar{border:none;background:none;display:grid;width:100%;grid-template-columns:minmax(4.8em,1fr) minmax(.75rem,3fr) minmax(8.25em,auto);padding:.52rem;text-align:left;font-size:.88rem}
.bar strong{text-align:right;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.bar i{background:var(--surface-inset);border-radius:2rem;overflow:hidden}
.bar b{display:block;height:.6rem;border-radius:2rem;background:linear-gradient(90deg,var(--brand-500),#37aaa3)}
button:hover{background:var(--surface-selected)}
.actions{margin-top:.8rem;font-size:.86rem}
.actions button:first-child{background:var(--brand-500);color:var(--text-on-brand)}
</style>
