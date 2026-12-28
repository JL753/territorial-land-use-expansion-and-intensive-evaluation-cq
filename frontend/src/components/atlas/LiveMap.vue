<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import type { MapPage } from '../../api/analysis'

const props = defineProps<{ pages:MapPage[]; selected?:string; title:string; before?:MapPage[]; split?:number; leftTitle?:string; exportable?:boolean }>()
const emit = defineEmits<{ select:[code:string] }>()
const hover = ref('')
const picture = ref<SVGSVGElement>()
const clipId = 'split-'+useId()
const previous = computed(()=>new Map(props.before?.flatMap(p=>p.features.map(f=>[f.properties.region_code,f.properties.value] as const))))
const cut = computed(()=>560*(props.split ?? 50)/100)
const format = new Intl.NumberFormat('zh-CN',{maximumFractionDigits:4})
const features = computed(() => props.pages.flatMap(p=>p.features))
// Fit these exact GeoJSON boundaries. Missing observations retain their outline.
const shapes = computed(() => {
  let west=Infinity, east=-Infinity, south=Infinity, north=-Infinity, low=Infinity, high=-Infinity
  const source = features.value.map(({geometry,properties})=>{
    const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
    for(const polygon of polygons) for(const ring of polygon) for(const pos of ring) {
      west=Math.min(west,pos[0]!); east=Math.max(east,pos[0]!)
      south=Math.min(south,pos[1]!); north=Math.max(north,pos[1]!)
    }
    for(const v of [properties.value,previous.value.get(properties.region_code)]){
      if (v != null && Number.isFinite(v)) { low=Math.min(low,v);high=Math.max(high,v) }
    }
    return {polygons,properties}
  })
  const cos = Math.cos((north+south)*Math.PI/360)
  const scale = Math.min(530/Math.max((east-west)*cos,1e-9),298/Math.max(north-south,1e-9))
  const rows = source.map(({polygons,properties:p})=>{
    const path = polygons.map(polygon=>polygon.map(ring=>ring.map((position,i)=>{
      const x=280 + (position[0]!-(west+east)/2)*cos*scale
      const y=160 - (position[1]!-(north+south)/2)*scale
      return (i?'L':'M')+x.toFixed(2)+' '+y.toFixed(2)
    }).join('')+'Z').join('')).join('')
    const color=(value:number|null|undefined)=>{
      if(value==null)return '#415569'
      const f=(value-low)/(high-low||1)
      return 'hsl('+(210-43*f)+' 76% '+(30+32*f)+'%)'
    }
    const display=(v:number|null|undefined)=>v==null?'缺测':format.format(v)+' '+p.unit
    const old=previous.value.get(p.region_code)
    return {path,fill:color(p.value),before:color(old),code:p.region_code,name:p.name,
      label:p.name+' · '+(props.before?display(old)+' → ':'')+display(p.value)}
  })
  return {rows,low,high}
})
const active = computed(()=>shapes.value.rows.find(row=>row.code===(hover.value||props.selected)))
function download(){
  if(!picture.value)return
  const svg=picture.value.cloneNode(true) as SVGSVGElement
  svg.setAttribute('viewBox','0 -46 560 404')
  svg.setAttribute('width','1120')
  svg.setAttribute('height','808')
  svg.querySelector('.highlight')?.remove()
  for(const path of svg.querySelectorAll('path')){
    path.setAttribute('fill-rule','evenodd')
    path.setAttribute('stroke','#bae6fd')
    path.setAttribute('stroke-width','.65')
  }
  const ns='http://www.w3.org/2000/svg'
  const background=document.createElementNS(ns,'rect')
  background.setAttribute('x','0');background.setAttribute('y','-46')
  background.setAttribute('width','560');background.setAttribute('height','404')
  background.setAttribute('fill','#08162d');svg.prepend(background)
  function label(y:number,value:string){
    const node=document.createElementNS(ns,'text')
    node.setAttribute('x','15');node.setAttribute('y',String(y))
    node.setAttribute('font-size','12');node.setAttribute('fill','white')
    node.textContent=value;svg.append(node)
  }
  label(-24,props.title)
  if(props.leftTitle)label(-5,'左侧 '+props.leftTitle+' · 右侧为当前期次')
  label(343,'由深到浅　'+format.format(shapes.value.low)+' — '+format.format(shapes.value.high)+'　灰色为缺测 · 仅供研究')
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)],{type:'image/svg+xml'}))
  link.download=props.title.replace(/[\\/:*?"<>|]/g,'_')+'.svg'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),5000)
}
</script>
<template>
  <figure>
    <figcaption>{{ active?.label || title }}</figcaption>
    <button v-if="exportable" type="button" class="export-map" @click="download">下载 SVG</button>
    <svg ref="picture" viewBox="0 0 560 320" role="img" :aria-label="title+'，可使用上方区县列表选择区域'" @mouseleave="hover=''">
      <path v-for="d in shapes.rows" :key="d.code" :d="d.path" :fill="d.fill" :class="{chosen:!before && d.code===selected}"
        @mouseenter="hover=d.code" @click="emit('select',d.code)"><title>{{ d.label }}</title></path>
      <template v-if="before">
        <defs><clipPath :id="clipId"><rect  :width="cut" height="320"/></clipPath></defs>
        <g :clip-path="'url(#'+clipId+')'">
          <path v-for="d in shapes.rows" :key="d.code" :d="d.path" :fill="d.before"
            @mouseenter="hover=d.code" @click="emit('select',d.code)"><title>{{ d.label }}</title></path>
        </g>
        <line :x1="cut" :x2="cut" y1="0" y2="320" stroke="#ffdc8a" stroke-width="2"/>
      </template>
      <path v-if="active" class="highlight" :d="active.path" />
    </svg>
    <div class="legend"><span>{{ format.format(shapes.low) }}</span><i></i><span>{{ format.format(shapes.high) }}</span><span>灰色为缺测</span></div>
  </figure>
</template>
<style scoped>
.export-map{margin:8px 16px;border:1px solid #7bd8d0;background:#113254;color:#d8fff9;border-radius:7px;padding:.4rem .8rem;cursor:pointer}
figure{position:relative;isolation:isolate;margin:0;background:radial-gradient(ellipse at 51% 42%,#193b58,#08162d 75%);border:1px solid #325876;border-radius:14px;overflow:hidden;color:#d8fff9}
figure::before{content:'';position:absolute;inset:0;z-index:-1;background:radial-gradient(#77c6fd55 1px,transparent 1px) center/16px 16px;opacity:.4}
figcaption{padding:.9rem 1rem 0;font-weight:650;min-height:2em}
svg{width:100%;display:block;max-height:320px;filter:drop-shadow(0 4px 0 #06486f) drop-shadow(0 6px 10px #208ab966)}
path{cursor:pointer;fill-rule:evenodd;stroke:#9bdce6;stroke-width:.8;transition:fill .12s}
path:hover,path.chosen{fill:#ffc86a}
.highlight{stroke:#fff4be;stroke-width:2.2;pointer-events:none;fill:none}
.legend{padding:.3rem 1rem .85rem;display:flex;align-items:center;flex-wrap:wrap;gap:.6rem;font-size:.73rem}
.legend i{background:linear-gradient(90deg,hsl(210 76% 30%),hsl(188 76% 46%),hsl(167 76% 62%));height:6px;width:32%;border-radius:4px}
</style>
