import type { RankRange, ResultRow, Transition } from '../../api/analysis'

export interface TransitionTotal { from_label: string; to_label: string; area_km2: number }

export function metricRows(rows: ResultRow[], metric: string): ResultRow[] {
  return rows.filter((row) => row.metric === metric)
}

export function rankedRows(rows: ResultRow[], year: number | null): ResultRow[] {
  return rows.filter((row) => row.metric === 'topsis_rank' && (year === null || row.year === year) && row.value !== null)
    .sort((a, b) => (a.value ?? 0) - (b.value ?? 0))
}

export function sensitivityExtent(rankRanges: RankRange[] | null, countyCount: number): number {
  return rankRanges?.reduce((top, item) => Math.max(top, item.max_rank), 1) ?? Math.max(1, countyCount)
}

export function transitionTotals(transitions: Transition[]): TransitionTotal[] {
  const totals = new Map<string, TransitionTotal>()
  for (const row of transitions) {
    const key = `${row.from_class}→${row.to_class}`
    const entry = totals.get(key)
    if (entry) entry.area_km2 += row.area_km2
    else totals.set(key, { from_label: row.from_label, to_label: row.to_label, area_km2: row.area_km2 })
  }
  return [...totals.values()].sort((a, b) => b.area_km2 - a.area_km2)
}

export function foldedClasses(totals: TransitionTotal[], limit = 8): { label: string; classes: string[] }[] {
  const byLabel = new Map<string, number>()
  for (const row of totals) byLabel.set(row.to_label, (byLabel.get(row.to_label) ?? 0) + row.area_km2)
  const sorted = [...byLabel].sort((a, b) => b[1] - a[1])
  const kept = sorted.slice(0, limit - 1).map(([label]) => label)
  const keptSet = new Set(kept)
  const classes = kept
  if (sorted.length >= limit) classes.push('其他')
  return classes.map((label) => ({ label, classes: label === '其他'
    ? sorted.filter(([name]) => !keptSet.has(name)).map(([name]) => name) : [label] }))
}

export function zeroInclusiveDomain(min: number, max: number, pad = 1.06): [number, number] {
  if (!(Number.isFinite(min) && Number.isFinite(max))) return [0, 1]
  const base = Math.max(Math.abs(min), Math.abs(max))
  if (base === 0) return [-1, 1]
  const edge = base * pad
  return min < 0 ? [-edge, edge] : [0, edge]
}
