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
export function rankingIntent(question: string) {
  const q = question.replace(/\s/g,'')
  const low = /最少|最小|最低|倒数|后[一二两三四五六七八九十\d]/.test(q)
  const high = /最多|最大|最高|前[一二两三四五六七八九十\d]/.test(q)
  if (low === high) return null
  const match = q.match(/(?:倒数|前|后|最多|最大|最小|最少|最低|最高)(?:的)?(\d+|[一二三四五六七八九十两]+)/)
  const n = !match ? 5 : match[1] === '两' ? 2 : Number(match[1]) || ' 一二三四五六七八九十'.indexOf(match[1]!)
  if (n < 1 || n > 100) return null
  return {ascending:low, limit:n}
}
