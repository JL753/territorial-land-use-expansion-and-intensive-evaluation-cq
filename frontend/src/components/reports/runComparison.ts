import type { Metric, Run } from '../../api/analysis'

export interface RunCompatibility {
  comparable: boolean
  reason: string
  note: string
}

function canonical(value: unknown): string {
  if (value === undefined) return 'undefined'
  if (Array.isArray(value)) return `[${value.map(canonical).join(',')}]`
  if (value && typeof value === 'object') {
    const record = value as Record<string, unknown>
    return `{${Object.keys(record).sort().map((key) => `${JSON.stringify(key)}:${canonical(record[key])}`).join(',')}}`
  }
  return JSON.stringify(value) ?? String(value)
}

function same(a: unknown, b: unknown): boolean {
  return canonical(a) === canonical(b)
}

function sameRegionScope(left: Run, right: Run): boolean {
  const a = [...left.region_codes].sort()
  const b = [...right.region_codes].sort()
  return a.length > 0 && same(a, b)
}

export function compareRuns(left: Run, right: Run): RunCompatibility {
  const incompatible = (reason: string): RunCompatibility => ({ comparable: false, reason, note: '' })
  if (left.status !== 'succeeded' || right.status !== 'succeeded') return incompatible('只有已发布成功的运行可以进行数值对照。')
  if (left.kind !== right.kind) return incompatible('研究类型不同，只能比较运行元数据，不能直接比较数值。')
  if (left.snapshot_id !== right.snapshot_id) return incompatible('资料快照不同，先比较数据版本差异；不直接计算结果差值。')
  if (left.boundary_edition_id !== right.boundary_edition_id) return incompatible('行政边界版本不同，区县统计范围不可直接对齐。')
  if (left.method_version !== right.method_version) return incompatible('分析方法版本不同，只能比较运行元数据；数值差值需要统一方法后重新计算。')
  if (!sameRegionScope(left, right)) return incompatible('区县样本范围不同。请先查看样本差异；共同子样本需要重新运行分析。')

  const a = left.parameters
  const b = right.parameters
  if (left.kind === 'expansion') {
    for (const key of ['product', 'legend_digest', 'built_class', 'stock_only', 'minimum_coverage']) {
      if (!same(a[key], b[key])) return incompatible(`扩张分析的 ${key} 输入设置不同，不能视为同口径结果。`)
    }
    if (typeof a.product !== 'string' || typeof a.legend_digest !== 'string' || typeof a.built_class !== 'number') {
      return incompatible('扩张分析缺少完整产品、分类图例或目标类别信息。')
    }
  } else if (left.kind === 'intensive') {
    if (!same(a.area_run_id, b.area_run_id)) return incompatible('两次集约评价引用的建设用地面积运行不同。')
    if (!same(a.indicators, b.indicators) || !same(a.definitions, b.definitions)) {
      return incompatible('评价指标或统计口径不同，不能直接比较综合得分。')
    }
    if (!same(a.group_set_id, b.group_set_id)) return incompatible('区县分组方案不同，不能直接比较分组结果。')
    if (typeof a.area_run_id !== 'number' || !Array.isArray(a.indicators) || !a.indicators.length) {
      return incompatible('集约评价缺少可核验的面积运行或评价指标。')
    }
  } else {
    for (const key of ['expansion_run_id', 'intensive_run_id', 'year', 'group_set_id']) {
      if (!same(a[key], b[key])) return incompatible(`关联分析的 ${key} 依赖不同，不能直接比较关联系数。`)
    }
    if (typeof a.expansion_run_id !== 'number' || typeof a.intensive_run_id !== 'number') {
      return incompatible('关联分析缺少已固定的扩张与集约依赖运行。')
    }
  }

  const notes: string[] = []
  if (left.kind === 'intensive' && a.weight_mode !== b.weight_mode) {
    notes.push('权重方案不同；名次或得分变化反映方案差异，不是统计置信区间。')
  }
  return { comparable: true, reason: '快照、边界、样本和关键输入口径一致，可以按共同指标与年份进行区县对照。', note: notes.join(' ') }
}

export function sharedMetrics(left: Run, right: Run): Metric[] {
  return left.metrics.flatMap((metric) => {
    const other = right.metrics.find((candidate) => candidate.key === metric.key && candidate.unit === metric.unit)
    if (!other) return []
    const years = metric.years.filter((year) => other.years.includes(year)
      && left.available_years.includes(year) && right.available_years.includes(year)).sort((a, b) => a - b)
    return years.length ? [{ ...metric, years }] : []
  })
}
