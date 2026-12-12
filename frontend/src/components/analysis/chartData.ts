import type { RankRange, ResultRow, Transition } from '../../api/analysis'

export interface TransitionTotal { from_label: string; to_label: string; area_km2: number }

export function metricRows(rows: ResultRow[], metric: string): ResultRow[] {
  return rows.filter((row) => row.metric === metric)
}

export function rankedRows(rows: ResultRow[], year: number | null): ResultRow[] {
  return rows.filter((row) => row.metric === 'topsis_rank' && (year === null || row.year === year) && row.value !== null)
    .sort((a, b) => (a.value ?? 0) - (b.value ?? 0))
}

export function sensitivityExtent(rankRanges: RankRange[] | null): number {
  return rankRanges?.reduce((top, item) => Math.max(top, item.max_rank - item.min_rank + 1), 1) ?? 1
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

export function zeroInclusiveDomain(min: number, max: number, pad = 1.06): [number, number] {
  if (!(Number.isFinite(min) && Number.isFinite(max))) return [0, 1]
  const base = Math.max(Math.abs(min), Math.abs(max))
  if (base === 0) return [-1, 1]
  const edge = base * pad
  return min < 0 ? [-edge, edge] : [0, edge]
}
