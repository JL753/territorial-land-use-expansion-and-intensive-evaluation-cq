<script setup lang="ts">
import { computed, ref } from 'vue'
import { period, saveResult, type Indicator } from './indicators'

const props=defineProps<{ field:Indicator; years:number[]; year:number; codes:string[]; names:Record<string,string> }>()
const plot=ref<SVGSVGElement>()
const colors=['#008579','#4965d1','#bf590e','#92359e']
const format=new Intl.NumberFormat('zh-CN',{maximumFractionDigits:4})
const single=computed(()=>props.years.length===1)
const series=computed(()=>props.codes.map((code,index)=>({
  name:props.names[code]||code,color:colors[index],current:props.field.values[props.year]?.[code],
  points:props.years.map((y,i)=>({year:y,index:i,value:props.field.values[y]?.[code]??null})),
})))
const limits=computed(()=>{
  const values=series.value.flatMap(line=>line.points.flatMap(p=>p.value===null?[]:[p.value]))
  if(!values.length)return {low:0,span:1}
  const low=Math.min(...values),high=Math.max(...values)
  const pad=(high-low||Math.abs(high)||1)*.12
  const min=single.value?Math.min(0,low-pad):low-pad
  const max=single.value?Math.max(0,high+pad):high+pad
  return {low:min,span:max-min}
})
function x(index:number){
  return single.value?112+(index+.5)*804/props.codes.length:112+index*804/(props.years.length-1)
}
function y(value:number){return 336-198*(value-limits.value.low)/limits.value.span}
function linePath(points:typeof series.value[number]['points']){
  return points.map((p,i)=>p.value===null?'':(points[i-1]?.value!=null?'L':'M')+x(i)+' '+y(p.value)).join(' ')
}
function exportSvg(){
  if(!plot.value)return
  const root=plot.value.cloneNode(true) as SVGSVGElement
  root.setAttribute('width','1440')
  root.setAttribute('height','648')
  root.setAttribute('color','#1c3046')
  root.setAttribute('font-family','Microsoft YaHei, sans-serif')
  const bg=document.createElementNS('http://www.w3.org/2000/svg','rect')
  bg.setAttribute('width','100%')
  bg.setAttribute('height','100%')
  bg.setAttribute('fill','white')
  root.prepend(bg)
  root.querySelectorAll('[data-stroke]').forEach((el,i)=>{
    el.setAttribute('color',colors[i]!)
  })
  saveResult(props.field.label+'-'+props.year+'.svg','image/svg+xml',new XMLSerializer().serializeToString(root))
}
defineExpose({exportSvg})
</script>

<template>
  <div class="plot" tabindex="0" aria-label="图表，可横向滚动">
    <svg ref="plot" viewBox="0 0 960 432" role="img" fill="currentColor" :aria-label="field.label+'区县对比'">
      <title>{{field.group}} · {{field.label}}区县对比</title>
      <text x="26" y="37" font-size="22" font-weight="700">{{field.label}} · {{field.unit}}</text>
      <text x="926" y="37" text-anchor="end" font-size="16">{{period(field,year)}} 年</text>
      <g v-for="n in 5" :key="n">
        <path :d="'M112 '+(336-(n-1)*49.5)+'H916'" fill="none" stroke="currentColor" opacity=".17" stroke-dasharray="5 6"/>
        <text x="102" :y="341-(n-1)*49.5" font-size="13" text-anchor="end">{{format.format(limits.low+(n-1)*limits.span/4)}}</text>
      </g>
      <path v-if="limits.low<0&&limits.low+limits.span>0" :d="'M112 '+y(0)+'H916'" stroke="currentColor" opacity=".5"/>
      <template v-if="!single">
        <g v-for="(date,i) in years" :key="date">
          <path v-if="date===year" :d="'M'+x(i)+' 132V342'" stroke="currentColor" opacity=".32"/>
          <text v-if="date===year||i%Math.ceil(years.length/12)===0" :x="x(i)" y="362" text-anchor="middle" font-size="14" :font-weight="date===year?'700':'400'">{{date}}</text>
        </g>
      </template>
      <g v-for="(line,i) in series" :key="codes[i]" data-stroke :class="'series-'+i" :color="line.color">
        <circle :cx="33+i*230" cy="73" r="6" fill="currentColor"/>
        <text :x="48+i*230" y="79" font-size="16" font-weight="600" fill="currentColor">{{line.name}}{{i===0?' · 基准':''}}</text>
        <text :x="48+i*230" y="104" font-size="17" fill="currentColor">{{line.current==null?'缺失':format.format(line.current)}}</text>
        <path v-if="!single" :d="linePath(line.points)" stroke="currentColor" stroke-width="3" fill="none" stroke-linejoin="round"/>
        <g v-for="p in line.points" :key="p.year">
          <template v-if="p.value!==null">
            <rect v-if="single" :x="x(i)-35" :y="Math.min(y(0),y(p.value))" width="70" :height="Math.abs(y(0)-y(p.value))" rx="5" fill="currentColor"/>
            <circle v-else :cx="x(p.index)" :cy="y(p.value)" :r="p.year===year?6:3.5" fill="currentColor">
              <title>{{line.name}} · {{p.year}} 年 · {{format.format(p.value)}} {{field.unit}}</title>
            </circle>
          </template>
        </g>
        <text v-if="single" :x="x(i)" y="362" font-size="14" text-anchor="middle" fill="currentColor">{{line.name}}</text>
      </g>
      <text x="26" y="393" font-size="14">{{field.source}}</text>
      <text x="26" y="416" font-size="13" opacity=".86">{{field.note}}</text>
    </svg>
  </div>
</template>
<style scoped>
.plot{overflow:auto;max-width:100%;color:var(--text-body)}
svg{display:block;width:100%;min-width:650px}
.series-0{color:var(--text-brand)}
.series-1{color:light-dark(#4058bc,#98baff)}
.series-2{color:light-dark(#af5108,#ffbc83)}
.series-3{color:light-dark(#883597,#e8a6ff)}
</style>
