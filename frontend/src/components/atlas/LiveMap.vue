<script setup lang="ts">
import { computed, ref } from 'vue'
import type { MapPage } from '../../api/analysis'

const props = defineProps<{ pages:MapPage[]; selected?:string; title:string }>()
const emit = defineEmits<{ select:[code:string] }>()
const hover = ref('')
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
    if (properties.value != null && Number.isFinite(properties.value)) {
      low=Math.min(low,properties.value);high=Math.max(high,properties.value)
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
    const fraction = p.value == null ? null : (p.value-low)/(high-low || 1)
    const fill = fraction === null ? '#415569' : 'hsl('+(210-43*fraction)+' 76% '+(30+32*fraction)+'%)'
    return {path,fill,code:p.region_code,name:p.name,
      label:p.name+' · '+(p.value == null?'缺测':format.format(p.value)+' '+p.unit)}
  })
  return {rows,low,high}
})
const active = computed(()=>shapes.value.rows.find(row=>row.code===(hover.value||props.selected)))
</script>
<template>
  <figure>
    <figcaption>{{ active?.label || title }}</figcaption>
    <svg viewBox="0 0 560 320" role="img" :aria-label="title+'，可使用上方区县列表选择区域'" @mouseleave="hover=''">
      <path v-for="d in shapes.rows" :key="d.code" :d="d.path" :fill="d.fill" :class="{chosen:d.code===selected}"
        @mouseenter="hover=d.code" @click="emit('select',d.code)"><title>{{ d.label }}</title></path>
      <path v-if="active" class="highlight" :d="active.path" />
    </svg>
    <div class="legend"><span>{{ format.format(shapes.low) }}</span><i></i><span>{{ format.format(shapes.high) }}</span><span>灰色为缺测</span></div>
  </figure>
</template>
<style scoped>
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
