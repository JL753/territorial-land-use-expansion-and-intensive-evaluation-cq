import type { Run, MapPage, MapFeatureProperties } from '../../api/analysis'
import { counties } from '../map/useAtlasLayers'

export type Observation = MapFeatureProperties & { value: number }
export function observations(pages: MapPage[]): Observation[] {
  return pages.flatMap(page => page.features.map(f => f.properties))
    .filter((row): row is Observation => row.value !== null && Number.isFinite(row.value))
}
export async function project(run: Run, metric: string, year: number, signal: AbortSignal) {
  const pages = await counties(run, {metric, year}, signal)
  return pages
}
export function orderRows(rows: Observation[], ascending: boolean) {
  return [...rows].sort((a,b) => (ascending ? a.value - b.value : b.value - a.value)
    || a.region_code.localeCompare(b.region_code))
}
export function defaultMetric(run: Run) {
  const preferred = run.kind === 'expansion' ? 'target_area_km2' : 'topsis_score'
  return run.metrics.find(m => m.key === preferred && m.years.length) ?? run.metrics.find(m => m.years.length)
}
export function rankingMetric(query:string) {
  const keys=[
    /转入/.test(query) && 'gain_area_km2', /转出/.test(query) && 'loss_area_km2',
    /净变化|净增|净减/.test(query) && 'net_area_km2',
    /得分|评分/.test(query) && 'topsis_score',
  ].filter(key=>typeof key==='string')
  if(keys.length>1)return 'ambiguous'
  return keys[0] ?? (/面积/.test(query)?'target_area_km2':null)
}
export function rankingIntent(question: string): {ascending:boolean;limit:number;offset?:number}|null {
  const q = question.replace(/\s/g,'')
  const low = /最少|最小|最低|倒数|后[一二两三四五六七八九十\d]/.test(q)
  const high = /最多|最大|最高|前[一二两三四五六七八九十\d]/.test(q)
  const place=q.match(/第(\d+|[一二三四五六七八九十两]+)/)
  if(place){
    const token=place[1]!
    const pos=/^\d+$/.test(token)?Number(token):' 一二三四五六七八九十'.indexOf(token.replace('两','二'))
    if(pos<1||pos>100||high||low&&!q.includes('倒数'))return null
    return {ascending:low,limit:pos,offset:pos-1}
  }
  if (low === high) return null
  const match = q.match(/(?:倒数|前|后|最多|最大|最小|最少|最低|最高)(?:的)?(\d+|[一二三四五六七八九十两]+)/)
  const n = !match ? 5 : match[1] === '两' ? 2 : Number(match[1]) || ' 一二三四五六七八九十'.indexOf(match[1]!)
  if (n < 1 || n > 100) return null
  return {ascending:low, limit:n}
}

// Use the same interpolated quartile definition for both fences, excluding missing observations.
export function changeFence(values:number[]){
  const x=values.filter(Number.isFinite).sort((a,b)=>a-b)
  if(x.length<8)return null
  function quartile(q:number){
    const t=(x.length-1)*q
    const i=Math.floor(t)
    return x[i]!+(t-i)*(x[i+1]!-x[i]!)
  }
  const a=quartile(.25), b=quartile(.75)
  const margin=1.5*(b-a)
  return {low:a-margin,high:b+margin}
}
