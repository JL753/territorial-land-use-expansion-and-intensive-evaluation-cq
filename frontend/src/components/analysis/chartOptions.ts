import type { AssociationPoint, Charts, Metric, ResultRow, Run, Transition } from '../../api/analysis'
import { orderedYears } from '../../stores/selection'
import { metricRows, rankedRows, sensitivityExtent, transitionTotals, zeroInclusiveDomain } from './chartData'
import { resultNumber } from './resultText'
import type { ChartOption } from './echartsSetup'

// Deliberately fixed data inks, independent of theme accent; validated against both chart surfaces.
export function chartPalette(dark: boolean) {
  return dark
    ? { surface: '#0b1725', ink: '#cadce7', line: '#304654', series: ['#338ced', '#e76624', '#00a888', '#d28e05'], ramp: ['#214472', '#84b9f3'] }
    : { surface: '#ffffff', ink: '#38505d', line: '#d8e4e6', series: ['#257de0', '#f47230', '#00b894', '#f2a600'], ramp: ['#cce3fd', '#1757ac'] }
}
export type ChartPalette = ReturnType<typeof chartPalette>
const light = chartPalette(false)
const lineSymbols = ['circle', 'diamond', 'triangle', 'rect']

export function countyLabel(code: string, names?: Record<string, string>): string {
  return names?.[code] ? `${names[code]} · ${code}` : code
}

function frame(run: Run, palette: ChartPalette, context = '') {
  const basis = `运行 #${run.run_id} · 快照 #${run.snapshot_id} · ${run.method_version}`
  return { backgroundColor: palette.surface,
    title: { subtext: context ? `${context}\n${basis}` : basis, subtextStyle: { color: palette.ink, fontSize: 11 } } }
}

function categories(data: (string | number)[], palette: ChartPalette, width = 88) {
  return { type: 'category', data, axisLine: { lineStyle: { color: palette.line } },
    axisLabel: { color: palette.ink, width, overflow: 'truncate' } }
}
function values(name: string, palette: ChartPalette) {
  return { type: 'value', name, nameTextStyle: { color: palette.ink },
    splitLine: { lineStyle: { color: palette.line } }, axisLabel: { color: palette.ink } }
}

export function trendRows(run: Run, metric: string, rows: ResultRow[], county: string | null) {
  const pinned = [...run.region_codes].sort().slice(0, light.series.length)
  const codes = county ? [county] : pinned
  const points = metricRows(rows, metric).filter((row) => codes.includes(row.region_code))
  return { points, codes: codes.filter((code) => points.some((point) => point.region_code === code)), pinned }
}

export function trendOption(run: Run, metric: Metric, rows: ResultRow[], county: string | null,
                            names?: Record<string, string>, palette = light): ChartOption {
  const { points, codes, pinned } = trendRows(run, metric.key, rows, county)
  const years = orderedYears(points.map((row) => row.year))
  const index = new Map(points.map((row) => [`${row.region_code}:${row.year}`, row]))
  return {
    ...frame(run, palette), grid: { left: 48, right: 65, top: codes.length > 1 ? 63 : 48, bottom: 30 },
    xAxis: categories(years, palette), yAxis: values(metric.unit, palette),
    tooltip: { trigger: 'axis', renderMode: 'richText', axisPointer: { type: 'cross' },
      valueFormatter: (value: unknown) => value === null ? '缺测' : `${resultNumber(value as number)} ${metric.unit}` },
    legend: codes.length > 1 ? { top: 29, left: 12, right: 8, type: 'scroll', textStyle: { color: palette.ink } } : undefined,
    series: codes.map((code) => {
      const slot = Math.max(pinned.indexOf(code), 0)
      return { type: 'line', name: countyLabel(code, names), connectNulls: false, symbol: lineSymbols[slot], symbolSize: 8,
        color: palette.series[slot], lineStyle: { width: 2 },
        endLabel: { show: codes.length > 1, formatter: code, color: palette.ink, fontSize: 10 }, labelLayout: { moveOverlap: 'shiftY' },
        data: years.map((year) => {
          const row = index.get(`${code}:${year}`)
          return row ? { value: row.value, region_code: code, year, metric: metric.key } : null
        }) }
    }),
  }
}

export function rankingOption(run: Run, rows: ResultRow[], year: number | null, names?: Record<string, string>, limit = 15,
                              palette = light): ChartOption {
  const ranked = rankedRows(rows, year).slice(0, limit)
  return {
    ...frame(run, palette), grid: { left: 102, right: 32, top: 38, bottom: 34 },
    yAxis: { ...categories(ranked.map((row) => countyLabel(row.region_code, names)), palette), inverse: true },
    xAxis: { ...values('', palette), min: 0, minInterval: 1 },
    tooltip: { trigger: 'item', renderMode: 'richText', valueFormatter: (value: unknown) => `第 ${resultNumber(value as number)} 名` },
    series: [{ type: 'bar', barMaxWidth: 17, itemStyle: { color: palette.series[0], borderRadius: [0, 4, 4, 0] },
      data: ranked.map((row) => ({ value: row.value, region_code: row.region_code, year: row.year, metric: row.metric })) }],
  }
}

export function transitionOption(run: Run, transitions: Transition[], palette = light): ChartOption {
  const plotted = transitionTotals(transitions).slice(0, 12)
  return {
    ...frame(run, palette), grid: { left: 108, right: 20, top: 38, bottom: 34 },
    yAxis: { ...categories(plotted.map((row) => `${row.from_label} → ${row.to_label}`), palette, 96), inverse: true },
    xAxis: { ...values('km²', palette), nameLocation: 'middle', nameGap: 21 },
    tooltip: { trigger: 'item', renderMode: 'richText', valueFormatter: (value: unknown) => `${resultNumber(value as number)} km²` },
    series: [{ type: 'bar', barMaxWidth: 17, itemStyle: { color: palette.series[0], borderRadius: [0, 4, 4, 0] },
      data: plotted.map((row) => row.area_km2) }],
  }
}

export function sensitivityOption(run: Run, sensitivity: Charts['sensitivity'], names?: Record<string, string>, palette = light): ChartOption {
  const ranges = sensitivity?.rank_ranges ?? []
  const extent = sensitivityExtent(ranges)
  const years = orderedYears(ranges.map((row) => row.year))
  const codes = [...new Set(ranges.map((row) => row.region_code))].sort()
  const codeIndex = new Map(codes.map((code, i) => [code, i]))
  return {
    ...frame(run, palette), grid: { left: 100, right: 20, top: 38, bottom: 72 },
    visualMap: extent <= 1 ? undefined : { min: 1, max: extent, dimension: 2, calculable: true, orient: 'horizontal', left: 'center', bottom: 4,
      inRange: { color: palette.ramp }, textStyle: { color: palette.ink }, text: ['跨度大', '跨度小'] },
    dataZoom: codes.length > 10 ? [{ type: 'inside', yAxisIndex: 0, startValue: 0, endValue: 9 }] : [],
    xAxis: categories(years, palette), yAxis: { ...categories(codes.map((code) => countyLabel(code, names)), palette), inverse: true },
    tooltip: { trigger: 'item', renderMode: 'richText', formatter: (params: unknown) => {
      const { data } = params as { data?: { region_code: string; year: number; min: number; max: number } }
      return data ? `${data.region_code} · ${data.year}\n名次 ${data.min}–${data.max}（跨度 ${data.max - data.min + 1}）` : ''
    } },
    series: [{ type: 'heatmap', itemStyle: { borderColor: palette.surface, borderWidth: 2, color: extent <= 1 ? palette.series[0] : undefined },
      data: ranges.map((row) => ({ value: [years.indexOf(row.year), codeIndex.get(row.region_code), row.max_rank - row.min_rank + 1],
        region_code: row.region_code, min: row.min_rank, max: row.max_rank, year: row.year, metric: 'topsis_rank' })) }],
  }
}

export function associationOption(run: Run, points: AssociationPoint[], association: Charts['association'], names?: Record<string, string>, palette = light): ChartOption {
  const summary = association
    ? association.rho === null ? `ρ 无法计算 · n=${association.n}`
      : `Spearman ρ=${association.rho.toFixed(3)} · n=${association.n} · 不证明因果`
    : '尚未发布关联系数'
  const y = points.length ? zeroInclusiveDomain(0, Math.max(1, ...points.map((point) => point.y))) : [0, 1]
  return {
    ...frame(run, palette, summary), grid: { left: 48, right: 18, top: 63, bottom: 46 },
    xAxis: { ...values(points[0]?.x_unit ?? '', palette), nameLocation: 'middle', nameGap: 29 },
    yAxis: { ...values(points[0]?.y_unit ?? '', palette), min: y[0], max: y[1] },
    tooltip: { trigger: 'item', renderMode: 'richText', formatter: (params: unknown) => {
      const { data } = params as { data?: { value?: [number, number]; region_code?: string } }
      return data?.value ? `${data.region_code ?? ''}\n强度 ${resultNumber(data.value[0])} ${points[0]?.x_unit ?? ''}\n得分 ${resultNumber(data.value[1])} ${points[0]?.y_unit ?? ''}` : ''
    } },
    series: [{ type: 'scatter', symbolSize: 11, itemStyle: { color: palette.series[0], borderColor: palette.surface, borderWidth: 2 },
      data: points.map((point) => ({ value: [point.x, point.y], region_code: point.region_code, year: point.year,
        start_year: point.start_year, metric: 'association_topsis_score', names: countyLabel(point.region_code, names) })) }],
  }
}

export function groupOption(run: Run, groups: Record<string, unknown>[], palette = light): ChartOption {
  const data = groups.map((row) => ({ value: (row.x as { mean?: number } | undefined)?.mean ?? null,
    name: String(row.group), year: Number(row.year) }))
  return {
    ...frame(run, palette), grid: { left: 48, right: 16, top: 48, bottom: 30 },
    xAxis: categories(data.map((row) => row.name), palette), yAxis: values('%/年', palette),
    tooltip: { trigger: 'item', renderMode: 'richText', valueFormatter: (value: unknown) => `${resultNumber(value as number)} %/年` },
    series: [{ type: 'bar', barMaxWidth: 24, itemStyle: { color: palette.series[0], borderRadius: [4, 4, 0, 0] }, data }],
  }
}
