import { isDigest, isId, isObject, type ReplyScope, type ResultSelection } from '../../api/agent'
import { analysisApi, apiQuery, type Run } from '../../api/analysis'
import type { Evidence } from '../../api/library'
import { ApiError, requestJson } from '../../api/http'
import type { ResultEvent } from '../../api/streams'
import type { SelectionFocus } from '../../stores/selection'

export interface InputSource extends Partial<Evidence> { asset_sha256: string; location: Record<string, unknown> }
export interface RunEvidence {
  run_id: number; snapshot_id: number; method_version: string; evidence_key: string
  inputs: InputSource[]
}
interface PanelPointer { fact_id: number; boundary_edition_id: number; region_code: string; year: number; indicator_key: string }
interface CheckedCitation { run: Run; focus: SelectionFocus; evidence: RunEvidence }

const denied = (message: string) => new ApiError(0, 'invalid_citation', message)
export const pinnedTo = (result: ResultEvent, scope: ReplyScope) => result.snapshotId === scope.snapshot_id && result.runId === scope.run_id

async function checkedRun(result: ResultEvent, scope: ReplyScope, signal: AbortSignal): Promise<Run> {
  if (!pinnedTo(result, scope) || !isId(scope.run_id)) throw denied('引文不属于这次提问固定的快照与运行。')
  const run = await analysisApi.run(scope.run_id, signal)
  if (run.snapshot_id !== scope.snapshot_id || run.run_id !== scope.run_id || run.status !== 'succeeded') {
    throw denied('此引文不是该快照已发布的运行成果。')
  }
  return run
}

function mapFocus(run: Run, citation: ResultSelection): SelectionFocus {
  if (citation.region_code !== null && !run.region_codes.includes(citation.region_code)) {
    throw denied('引文不在该运行的区县范围，不能上墙。')
  }
  const metric = run.metrics.find((item) => item.key === citation.metric)
  if (!metric) throw denied('引文不在该运行的指标范围，不能上墙。')
  const years = metric.years.filter((year) => run.available_years.includes(year))
  const year = citation.year ?? (years.length ? Math.max(...years) : null)
  if (year === null || !years.includes(year)) throw denied('引文不在该指标的可用年份范围，不能上墙。')
  return { regionCode: citation.region_code, year, metric: metric.key }
}

export async function verifyCitation(result: ResultEvent, scope: ReplyScope, signal: AbortSignal): Promise<CheckedCitation> {
  const citation = result.selection
  if (result.tool !== 'ranking' || !citation || citation.snapshot_id !== scope.snapshot_id || citation.run_id !== scope.run_id) {
    throw denied('地图引文不属于这次提问固定的快照与运行。')
  }
  const run = await checkedRun(result, scope, signal)
  const focus = mapFocus(run, citation)
  const rows = await analysisApi.rows(run.run_id, { year: focus.year ?? undefined, metric: citation.metric,
    region_code: focus.regionCode ?? undefined }, signal)
  const keys: unknown[] = Array.isArray(result.sources.evidence_keys) ? result.sources.evidence_keys : []
  const match = rows.results.find((row) => row.year === focus.year && row.metric === citation.metric
    && (focus.regionCode ? row.region_code === focus.regionCode : run.region_codes.includes(row.region_code))
    && isDigest(row.evidence_key) && keys.includes(row.evidence_key))
  if (!match) throw denied('已发布的结果表中没有对应的来源与结果行，不能上墙。')
  const evidence = await requestJson<RunEvidence>(`/analysis/runs/${run.run_id}/evidence${apiQuery({ evidence_key: match.evidence_key })}`, { signal })
  if (evidence.run_id !== run.run_id || evidence.snapshot_id !== run.snapshot_id || evidence.evidence_key !== match.evidence_key) {
    throw denied('来源返回的范围与已核对的运行不一致。')
  }
  return { run, focus, evidence }
}

export async function verifyReport(result: ResultEvent, scope: ReplyScope, signal: AbortSignal) {
  const run = await checkedRun(result, scope, signal)
  return { run, text: await analysisApi.report(run.run_id, signal) }
}

export function panelPointers(result: ResultEvent): PanelPointer[] {
  if (!['query_panel', 'district_profile'].includes(result.tool) || !Array.isArray(result.data.rows)) return []
  const ids: unknown[] = Array.isArray(result.sources.fact_ids) ? result.sources.fact_ids : []
  const rows: unknown[] = result.data.rows
  return rows.flatMap((row) => {
    if (!isObject(row)) return []
    const { fact_id, boundary_edition_id, region_code, year, indicator_key } = row
    return isId(fact_id) && ids.includes(fact_id) && isId(boundary_edition_id) && typeof region_code === 'string' && /^\d{6}$/.test(region_code)
      && isId(year) && year <= 9999 && typeof indicator_key === 'string' && /^[\w-]{1,64}$/.test(indicator_key)
      ? [{ fact_id, boundary_edition_id, region_code, year, indicator_key }] : []
  })
}

export async function verifyPanel(result: ResultEvent, scope: ReplyScope, pointer: PanelPointer, signal: AbortSignal) {
  if (!pinnedTo(result, scope)) throw denied('面板引文不属于这次提问固定的范围。')
  const { boundary_edition_id, region_code, year, indicator_key } = pointer
  const params = { snapshot_id: scope.snapshot_id, boundary_edition_id, region_code, year, indicator: indicator_key }
  const page = await requestJson<{ snapshot_id: number; results: { fact_id: number; evidence: Evidence[] }[] }>(`/observations${apiQuery(params)}`, { signal })
  const row = page.snapshot_id === scope.snapshot_id && page.results.find((item) => item.fact_id === pointer.fact_id)
  if (!row) throw denied('未能在指定快照核对到该面板事实。')
  return row.evidence
}
