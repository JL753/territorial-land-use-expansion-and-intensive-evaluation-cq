import { describe, expect, it } from 'vitest'
import type { Run } from '../../api/analysis'
import { compareRuns, sharedMetrics } from './runComparison'

function makeRun(overrides: Partial<Run> = {}): Run {
  return {
    run_id: 1, job_id: 'job-1', snapshot_id: 7, kind: 'intensive', title: '集约评价',
    method_version: 'pooled-topsis-v2', parameters: {
      area_run_id: 10, indicators: ['population_resident', 'secondary'], definitions: {},
      group_set_id: null, weight_mode: 'entropy',
    },
    boundary_edition_id: 3, region_codes: ['500101', '500102'], status: 'succeeded',
    stage: 'publish', completed: 1, total: 1, error: null, created_at: '2026-01-01T00:00:00Z',
    available_years: [2020, 2022],
    metrics: [
      { key: 'topsis_score', label: '综合得分', unit: '分', years: [2020, 2022], min: 0, max: 1 },
      { key: 'topsis_rank', label: '综合排名', unit: '名', years: [2020], min: 1, max: 38 },
    ],
    quality: {}, artifacts: {}, freshness: null,
    ...overrides,
  }
}

describe('固定运行对照资格', () => {
  it('允许相同数据与指标口径下比较不同权重方案', () => {
    const left = makeRun()
    const right = makeRun({ run_id: 2, parameters: { ...makeRun().parameters, weight_mode: 'equal' } })
    const result = compareRuns(left, right)
    expect(result.comparable).toBe(true)
    expect(result.note).toContain('权重方案不同')
  })

  it('阻止跨快照、跨边界或跨样本范围的数值差值', () => {
    const left = makeRun()
    expect(compareRuns(left, makeRun({ snapshot_id: 8 })).reason).toContain('资料快照不同')
    expect(compareRuns(left, makeRun({ boundary_edition_id: 4 })).reason).toContain('边界版本不同')
    expect(compareRuns(left, makeRun({ method_version: 'pooled-topsis-v1' })).reason).toContain('方法版本不同')
    expect(compareRuns(left, makeRun({ region_codes: ['500101'] })).reason).toContain('样本范围不同')
  })

  it('扩张分析必须保持产品、图例和目标类别一致', () => {
    const base = makeRun({
      kind: 'expansion',
      parameters: { product: 'IO', legend_digest: 'legend-1', built_class: 1, stock_only: false, minimum_coverage: 0.95 },
    })
    const changed = makeRun({
      kind: 'expansion',
      parameters: { product: 'WorldCover', legend_digest: 'legend-2', built_class: 50, stock_only: false, minimum_coverage: 0.95 },
    })
    expect(compareRuns(base, changed).comparable).toBe(false)
    expect(compareRuns(base, changed).reason).toContain('product')
  })

  it('只返回单位与年份都一致的共同指标', () => {
    const left = makeRun()
    const right = makeRun({ run_id: 2, metrics: [
      { key: 'topsis_score', label: '综合得分', unit: '分', years: [2022], min: 0, max: 1 },
      { key: 'topsis_rank', label: '综合排名', unit: '位', years: [2020], min: 1, max: 38 },
    ] })
    expect(sharedMetrics(left, right).map((item) => [item.key, item.years])).toEqual([
      ['topsis_score', [2022]],
    ])
  })
})
