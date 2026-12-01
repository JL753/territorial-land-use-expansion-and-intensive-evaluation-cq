import type { AssociationPoint, Charts, Metric, ResultRow, Run, Transition } from '../../api/analysis'
import { orderedYears } from '../../stores/selection'
import { foldedClasses, metricRows, rankedRows, sensitivityExtent, transitionTotals, zeroInclusiveDomain, type TransitionTotal } from './chartData'
import { resultNumber } from './resultText'
import type { ChartOption } from './echartsSetup'

export const categorical = ['#338ced', '#e76624', '#00a888', '#d28e05'] as const
const surface = '#0b1725', ink = '#a9c7d8', line = '#254254'
const maxSeries = categorical.length

export function countyLabel(code: string, names?: Record<string, string>): string {
  return names?.[code] ? `${names[code]} · ${code}` : code
}

function subtext(run: Run): string {
  return `运行 #${run.run_id} · 快照 #${run.snapshot_id} · ${run.method_version}`
}

export function trendOption(run: Run, metric: Metric, rows: ResultRow[], county: string | null, names?: Record<string, string>): ChartOption {
  const points = metricRows(rows, metric.key)
  const years = orderedYears(points.map((row) => row.year))
  const codes = [...new Set(points.map((row) => row.region_code))].sort()
  const shown = county ? codes.filter((code) => code === county) : codes.slice(0, maxSeries)
  return {
    title: { subtext: subtext(run) }, grid: { left: 52, right: 16, top: 46, bottom: 30 },
    xAxis: { type: 'category', data: years, axisLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
    yAxis: { type: 'value', name: metric.unit, nameTextStyle: { color: ink }, splitLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
    tooltip: { trigger: 'axis', valueFormatter: (value: unknown) => value === null ? '缺测' : `${resultNumber(value as number)} ${metric.unit}` },
    legend: shown.length > 1 ? { top: 2, right: 8, textStyle: { color: ink } } : undefined,
    series: shown.map((code, index) => ({ type: 'line', name: countyLabel(code, names), connectNulls: false, symbolSize: 7,
      color: categorical[index], lineStyle: { width: 2 },
      data: years.map((year) => points.find((row) => row.region_code === code && row.year === year)?.value ?? null) })),
  }
}

export function rankingOption(run: Run, rows: ResultRow[], year: number | null, names?: Record<string, string>, limit = 15): ChartOption {
  const ranked = rankedRows(rows, year).slice(0, limit)
  return {
    title: { subtext: subtext(run) }, grid: { left: 48, right: 24, top: 30, bottom: 30 },
    xAxis: { type: 'category', data: ranked.map((row) => countyLabel(row.region_code, names)),
      axisLine: { lineStyle: { color: line } }, axisLabel: { color: ink, interval: 0, rotate: 28 } },
    yAxis: { type: 'value', name: '名次', min: 1, inverse: true, minInterval: 1, nameTextStyle: { color: ink },
      splitLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
    tooltip: { trigger: 'item', valueFormatter: (value: unknown) => `第 ${resultNumber(value as number)} 名` },
    series: [{ type: 'bar', barWidth: '55%', itemStyle: { color: categorical[0] },
      data: ranked.map((row) => ({ value: row.value, region_code: row.region_code, year: row.year, metric: row.metric })) }],
  }
}

export function transitionOption(run: Run, transitions: Transition[]): ChartOption {
  const totals = transitionTotals(transitions)
  const folded = foldedClasses(totals)
  const fromLabels = [...new Set(totals.map((row) => row.from_label))]
  function pairArea(from: string, classes: string[]): number {
    return totals.filter((row) => row.from_label === from && classes.includes(row.to_label))
      .reduce((sum, row) => sum + row.area_km2, 0)
  }
  return {
    title: { subtext: subtext(run) }, grid: { left: 48, right: 16, top: 46, bottom: 30 },
    xAxis: { type: 'category', data: fromLabels, axisLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
    yAxis: { type: 'value', name: 'km²', nameTextStyle: { color: ink }, splitLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
    tooltip: { trigger: 'item', valueFormatter: (value: unknown) => `${resultNumber(value as number)} km²` },
    legend: { top: 2, right: 8, type: 'scroll', textStyle: { color: ink } },
    series: folded.map((item, index) => ({ type: 'bar', stack: 'total', name: item.label, color: categorical[index % maxSeries],
      barMaxWidth: 42, itemStyle: { borderColor: surface, borderWidth: 2 },
      data: fromLabels.map((from) => ({ value: pairArea(from, item.classes), from_label: from, to_label: item.label })) })),
  }
}

export function sensitivityOption(run: Run, sensitivity: Charts['sensitivity'], names?: Record<string, string>): ChartOption {
  const ranges = [...(sensitivity?.rank_ranges ?? [])].sort((a, b) => a.max_rank - b.max_rank)
  const extent = sensitivityExtent(sensitivity?.rank_ranges ?? null, run.region_codes.length)
  return {
    title: { subtext: subtext(run) }, grid: { left: 110, right: 24, top: 30, bottom: 72 },
    visualMap: { min: 1, max: extent, calculable: true, orient: 'horizontal', left: 'center', bottom: 6,
      inRange: { color: ['#6aabf1', '#1757ac'] }, textStyle: { color: ink }, text: ['名次跨度大', '名次跨度小'] },
    dataZoom: [{ type: 'inside', yAxisIndex: 0 }],
    xAxis: { type: 'category', data: [...new Set(ranges.map((row) => row.year))], axisLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
    yAxis: { type: 'category', data: ranges.map((row) => countyLabel(row.region_code, names)), axisLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
    tooltip: { trigger: 'item', valueFormatter: (value: unknown) => {
      const pair = value as number[]
      return `名次 ${pair[0]}–${pair[1]}（跨度 ${pair[1] - pair[0] + 1}）`
    } },
    series: [{ type: 'heatmap', data: ranges.map((row) => ({ value: [row.min_rank, row.max_rank], region_code: row.region_code,
      year: row.year, metric: 'topsis_rank' })) }],
  }
}

export function associationOption(run: Run, points: AssociationPoint[], association: Charts['association'], names?: Record<string, string>): ChartOption {
  const summary = association
    ? association.rho === null ? `ρ 无法计算 · n=${association.n} · ${association.reason ?? '样本不足'}`
      : `Spearman ρ=${association.rho.toFixed(3)} · n=${association.n} · 描述性口径，不证明因果`
    : '尚未发布关联系数'
  const y = points.length ? zeroInclusiveDomain(0, Math.max(1, ...points.map((point) => point.y))) : [0, 1]
  return {
    title: { subtext: `${summary}\n${subtext(run)}` }, grid: { left: 52, right: 24, top: 58, bottom: 30 },
    xAxis: { type: 'value', name: points[0]?.x_unit ?? '', nameTextStyle: { color: ink }, splitLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
    yAxis: { type: 'value', name: points[0]?.y_unit ?? '', min: y[0], max: y[1], nameTextStyle: { color: ink }, splitLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
    tooltip: { trigger: 'item', formatter: (params: unknown) => {
      const item = params as { data?: { value?: [number, number]; region_code?: string } }
      const data = item.data
      if (!data?.value) return ''
      return `${data.region_code ?? ''}<br/>强度 ${resultNumber(data.value[0])} ${points[0]?.x_unit ?? ''}<br/>得分 ${resultNumber(data.value[1])} ${points[0]?.y_unit ?? ''}`
    } },
    series: [{ type: 'scatter', symbolSize: 11, itemStyle: { color: categorical[0], borderColor: surface, borderWidth: 2 },
      data: points.map((point) => ({ value: [point.x, point.y], region_code: point.region_code, year: point.year,
        start_year: point.start_year, metric: 'association_topsis_score', names: countyLabel(point.region_code, names) })) }],
  }
}

export function groupOption(run: Run, groups: Record<string, unknown>[]): ChartOption {
  const data = groups.map((row) => ({ value: (row.x as { mean?: number } | undefined)?.mean ?? null,
    name: String(row.group), year: Number(row.year) }))
  return {
    title: { subtext: subtext(run) }, grid: { left: 48, right: 16, top: 30, bottom: 30 },
    xAxis: { type: 'category', data: data.map((row) => row.name), axisLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
    yAxis: { type: 'value', name: '%/年', nameTextStyle: { color: ink }, splitLine: { lineStyle: { color: line } }, axisLabel: { color: ink } },
    tooltip: { trigger: 'item', valueFormatter: (value: unknown) => `${resultNumber(value as number)} %/年` },
    series: [{ type: 'bar', barWidth: '45%', itemStyle: { color: categorical[0] }, data }],
  }
}

export type { TransitionTotal }
