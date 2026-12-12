import { defineStore } from 'pinia'
import { computed, onScopeDispose, ref } from 'vue'
import type { Metric, Run } from '../api/analysis'
import { onSessionEnded } from '../api/http'

export interface SelectionFocus {
  regionCode: string | null
  year: number | null
  metric: string | null
}
export interface ResultSelection extends SelectionFocus {
  snapshotId: number | null
  runId: number | null
}

export type RunScope = Pick<Run, 'run_id' | 'snapshot_id' | 'status' | 'available_years' | 'region_codes' | 'metrics'>
export const focusKeys = ['snapshot_id', 'run_id', 'region_code', 'year', 'metric'] as const

export function orderedYears(availableYears: readonly number[]): number[] {
  return [...new Set(availableYears)].sort((a, b) => a - b)
}

export function metricYears(run: Pick<Run, 'available_years'>, metric?: Metric): number[] {
  return metric ? orderedYears(metric.years.filter((year) => run.available_years.includes(year))) : []
}

export function normalizedYear(year: number | null, availableYears: readonly number[]): number | null {
  if (year !== null && availableYears.includes(year)) return year
  return availableYears.length ? Math.max(...availableYears) : null
}

export function nextYear(year: number | null, availableYears: readonly number[]): number | null {
  const ordered = orderedYears(availableYears)
  const index = year === null ? -1 : ordered.indexOf(year)
  return ordered.length ? ordered[(index + 1) % ordered.length] ?? null : null
}

export function numericQuery(value: unknown): number | null {
  if (typeof value !== 'string' || !/^[1-9]\d*$/.test(value)) return null
  const id = Number(value)
  return Number.isSafeInteger(id) ? id : null
}

export function selectionFromQuery(query: Record<string, unknown>): ResultSelection {
  return {
    snapshotId: numericQuery(query.snapshot_id), runId: numericQuery(query.run_id),
    regionCode: typeof query.region_code === 'string' && /^\d{6}$/.test(query.region_code) ? query.region_code : null,
    year: numericQuery(query.year), metric: typeof query.metric === 'string' ? query.metric : null,
  }
}

export function selectionQuery(selection: ResultSelection): Record<(typeof focusKeys)[number], string | undefined> {
  return {
    snapshot_id: selection.snapshotId?.toString(), run_id: selection.runId?.toString(),
    region_code: selection.regionCode ?? undefined, year: selection.year?.toString(), metric: selection.metric ?? undefined,
  }
}

export function projectRunSelection(run: RunScope, { regionCode = null, year = null, metric = null }: Partial<SelectionFocus> = {}): ResultSelection {
  const resolved = run.metrics.find((item) => item.key === metric) ?? run.metrics[0]
  return {
    snapshotId: run.snapshot_id,
    runId: run.run_id,
    regionCode: regionCode && /^\d{6}$/.test(regionCode) && run.region_codes.includes(regionCode) ? regionCode : null,
    year: normalizedYear(year, metricYears(run, resolved)),
    metric: resolved?.key ?? null,
  }
}

const empty = (): ResultSelection => ({ snapshotId: null, runId: null, regionCode: null, year: null, metric: null })
export const useSelectionStore = defineStore('researchSelection', () => {
  const state = ref(empty())
  function clear() { state.value = empty() }
  onScopeDispose(onSessionEnded(clear))

  function applyRun(run: RunScope, focus: Partial<SelectionFocus> = {}): boolean {
    if (run.status !== 'succeeded') return false
    const previous = state.value.runId === run.run_id && state.value.snapshotId === run.snapshot_id ? state.value : empty()
    state.value = projectRunSelection(run, { ...previous, ...focus })
    return true
  }

  return { state, snapshotId: computed(() => state.value.snapshotId), runId: computed(() => state.value.runId),
    regionCode: computed(() => state.value.regionCode), year: computed(() => state.value.year),
    metric: computed(() => state.value.metric), applyRun, clear }
})
