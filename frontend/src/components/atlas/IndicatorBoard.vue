<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import IndicatorChart from './IndicatorChart.vue'
import { indicatorCsv, observationsAt, period, saveResult, type Dataset } from './indicators'

const props=defineProps<{data:Dataset;initialYear?:number;initialCode?:string}>()
const fieldKey=ref(props.data.fields[0]!.key)
const field=computed(()=>props.data.fields.find(f=>f.key===fieldKey.value)??props.data.fields[0]!)
const groups=computed(()=>Array.from(new Set(props.data.fields.map(f=>f.group))))
const year=ref(props.initialYear??0)
const years=computed(()=>Object.keys(field.value.values).map(Number).sort((a,b)=>a-b))
const dates=computed(()=>field.value.section?[year.value]:years.value)
const codes=ref<string[]>(props.initialCode?[props.initialCode]:[])
const search=ref('')
const reverse=ref(false)
const chart=ref<InstanceType<typeof IndicatorChart>>()
const format=new Intl.NumberFormat('zh-CN',{maximumFractionDigits:4})
const rows=computed(()=>observationsAt(field.value,year.value,props.data.names))
const valid=computed(()=>rows.value.filter(row=>row.value!==null))
const selected=computed(()=>codes.value.map(code=>rows.value.find(row=>row.code===code)!).filter(Boolean))
const filtered=computed(()=>{
  const result=rows.value.filter(r=>r.code.includes(search.value.trim())||r.name.includes(search.value.trim()))
  return reverse.value?result.reverse():result
})
const median=computed(()=>{
  const n=valid.value.length
  if(!n)return null
  return (valid.value[Math.floor((n-1)/2)]!.value!+valid.value[Math.floor(n/2)]!.value!)/2
})
const sample=computed(()=>Object.keys(props.data.names).length)
watch(field,()=>{
  if(!years.value.includes(year.value))year.value=years.value.at(-1)??0
  search.value=''
  reverse.value=false
},{immediate:true})
watch(rows,()=>{
  const available=rows.value.map(r=>r.code)
  const kept=codes.value.filter(c=>available.includes(c))
  for(const r of valid.value){
    if(kept.length>=2)break
    if(!kept.includes(r.code))kept.push(r.code)
  }
  codes.value=kept
},{immediate:true})
function toggle(code:string){
  if(codes.value.includes(code)){
    if(codes.value.length>1)codes.value=codes.value.filter(c=>c!==code)
  }else if(codes.value.length<4)codes.value=[...codes.value,code]
}
function baseline(code:string){codes.value=[code,...codes.value.filter(c=>c!==code)]}
function delta(value:number|null){
  const ref=selected.value[0]?.value
  if(value==null||ref==null)return '缺失'
  const d=value-ref
  return (d>0?'+':'')+format.format(d)
}
function download(compare:boolean){
  const content=indicatorCsv(field.value,props.data.names,dates.value,compare?codes.value:undefined)
  saveResult(field.value.label+'-'+(compare?'对比':'全样本')+'-'+year.value+'.csv','text/csv',content)
}
</script>
<template>
  <section class="board" aria-label="区县指标分析">
    <div v-if="groups.length>1" class="groups">
      <button v-for="g in groups" :key="g" :aria-pressed="field.group===g"
        @click="fieldKey=data.fields.find(f=>f.group===g)!.key">{{g}}</button>
    </div>
    <div class="filters">
      <label v-if="data.fields.length>1">研究指标
        <select v-model="fieldKey" aria-label="研究指标">
          <optgroup v-for="g in groups" :key="g" :label="g">
            <option v-for="f in data.fields.filter(item=>item.group===g)" :key="f.key" :value="f.key">{{f.label}} · {{f.unit}}</option>
          </optgroup>
        </select>
      </label>
      <strong v-else>{{field.label}} · {{field.unit}}</strong>
      <label>统计时段
        <select v-model.number="year" aria-label="统计时段">
          <option v-for="date in years" :key="date" :value="date">{{period(field,date)}} 年</option>
        </select>
      </label>
      <div class="tools">
        <button @click="download(false)">全样本 CSV</button>
        <button :disabled="!codes.length" @click="download(true)">对比 CSV</button>
        <button class="primary" :disabled="!codes.length" @click="chart?.exportSvg()">导出 SVG</button>
      </div>
    </div>
    <div class="stats" aria-live="polite">
      <div><small>有效区县 / 资料区县</small><b>{{valid.length}} / {{sample}}</b><small>未入样或缺失 {{sample-valid.length}} 个</small></div>
      <div><small>{{field.key.endsWith('_rank')?'排名最前':'最高值'}} · {{valid[0]?.name||'—'}}</small><b>{{valid.length?format.format(valid[0]!.value!):'—'}}</b><small>{{field.unit}}</small></div>
      <div><small>样本中位数</small><b>{{median==null?'—':format.format(median)}}</b><small>{{field.unit}}</small></div>
      <div><small>{{field.key.endsWith('_rank')?'排名最后':'最低值'}} · {{valid.at(-1)?.name||'—'}}</small><b>{{valid.length?format.format(valid.at(-1)!.value!):'—'}}</b><small>{{field.unit}}</small></div>
    </div>
    <div class="layout">
      <section class="panel results">
        <div class="heading"><h3>区县列表</h3><button @click="reverse=!reverse">{{reverse?'逆序':'顺序'}} ⇅</button></div>
        <input v-model="search" placeholder="输入名称或区划代码" aria-label="搜索区县">
        <div class="ranking">
          <button v-for="row in filtered" :key="row.code" :aria-pressed="codes.includes(row.code)"
            :disabled="codes.includes(row.code)?codes.length===1:codes.length>=4" @click="toggle(row.code)">
            <small>{{row.rank??'—'}}</small><span>{{row.name}}</span><strong>{{row.value===null?'缺失':format.format(row.value)}}</strong><b>{{codes.includes(row.code)?'✓':'+'}}</b>
          </button>
          <p v-if="!filtered.length">没有匹配的区县。</p>
        </div>
        <small>已选 {{codes.length}} / 4 · 点击添加或移除</small>
      </section>
      <section class="panel compare">
        <div class="heading"><h3>{{field.section||dates.length===1?'同一时段对比':'历年趋势'}}</h3>
          <button :disabled="!valid.length" @click="codes=valid.slice(0,4).map(r=>r.code)">选取前四名</button>
        </div>
        <IndicatorChart v-if="selected.length" ref="chart" :codes="codes" :names="data.names" :field="field" :year="year" :years="dates" />
        <p v-else>本期暂无有效区县数据。</p>
        <div class="scroll">
          <table aria-label="已选区县差值"><thead><tr><th>区县</th><th>数值</th><th>较基准</th><th>操作</th></tr></thead>
            <tbody><tr v-for="(r,i) in selected" :key="r.code">
              <td>{{r.name}}</td><td>{{r.value===null?'缺失':format.format(r.value)}}</td>
              <td>{{i?delta(r.value):'基准'}}</td>
              <td><button v-if="i" :disabled="r.value===null" @click="baseline(r.code)">设为基准</button>
                <button v-if="codes.length>1" :aria-label="'移除'+r.name" @click="toggle(r.code)">移除</button></td>
            </tr></tbody>
          </table>
        </div>
      </section>
    </div>
    <p class="explain">{{field.source}}　·　{{field.note}} 全样本导出包含该指标的全部可比时段，不受名称筛选影响。缺失值留空。</p>
  </section>
</template>
<style scoped>
.board{container:board / inline-size;min-width:0;max-width:100%;color:var(--text-body);font-variant-numeric:tabular-nums}
.groups,.filters,.tools,.heading,.filters label{display:flex;flex-wrap:wrap;align-items:center;gap:.55rem}
button,select,input{font:inherit;color:inherit;background:var(--surface-field);border:1px solid var(--line);border-radius:.6rem;padding:.55rem .8rem;max-width:100%;font-size:.88rem}
button,select{cursor:pointer}
button[aria-pressed=true],button:hover:not(:disabled){color:var(--text-brand);background:var(--surface-selected);border-color:var(--text-brand)}
button:disabled{opacity:.68;cursor:default}
button.primary,.groups button[aria-pressed=true]{color:var(--text-on-brand);background:var(--brand-500);border-color:transparent;font-weight:650}
.filters{font-size:.86rem;gap:.9rem;margin:1rem 0}
.tools{margin-left:auto}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.8rem;margin-bottom:1rem}
.stats div,.panel{background:var(--surface-card);border:1px solid var(--line);border-radius:var(--radius-md);min-width:0;padding:1rem}
.stats div{background:linear-gradient(120deg,var(--surface-card) 30%,var(--surface-selected));display:grid;gap:.35rem;align-content:space-between}
.stats b{font-size:clamp(1.1rem,2.2cqw,1.8rem);letter-spacing:-.03em;overflow-wrap:anywhere;color:var(--text-heading)}
.stats div:nth-child(2) b{color:var(--text-brand)}
small,.explain{color:var(--text-muted);font-size:.82rem;line-height:1.55}
.layout{display:grid;grid-template-columns:minmax(17.5rem,29%) minmax(0,1fr);gap:1rem}
.heading{justify-content:space-between;margin-bottom:.8rem}
h3{margin:0;font-size:1rem}
.heading button,td button{font-size:.81rem;padding:.3rem .52rem;color:var(--text-brand)}
.results input{width:100%}
.ranking{margin:.65rem 0;overflow:auto;max-height:24rem}
.ranking button{display:grid;align-items:center;width:100%;grid-template-columns:1.5rem 1fr auto 1rem;gap:.35rem;padding:.64rem .36rem;text-align:left;border-color:transparent;background:transparent}
.ranking button[aria-pressed=true]{background:var(--surface-selected);color:var(--text-brand)}
.ranking span{overflow-wrap:anywhere}
.scroll{overflow:auto}
table{width:100%;font-size:.87rem;white-space:nowrap;border-collapse:collapse;text-align:right}
th,td{padding:.48rem .45rem;border-top:1px solid var(--line);height:2.6rem}
th:first-child,td:first-child{text-align:left}
td button+button{margin-left:.35rem}
.explain{margin:.8rem 0}
@container board (max-width:950px){.layout{grid-template-columns:minmax(0,1fr)}.ranking{max-height:12rem}.tools{margin-left:0}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}}
@container board (max-width:550px){.stats div,.panel{padding:.72rem}.stats{gap:.5rem}.filters label{width:100%;justify-content:space-between}.filters select{max-width:74%}.tools button{padding:.46rem}.groups button{flex:1 1 42%}}
</style>
