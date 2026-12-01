import type { Metric } from '../../api/analysis'

export const missingColor = '#28394b'
const neutral = '#586572'
const blue = ['#1757ac', '#257de0', '#6aabf1'] as const
const red = ['#944652', '#bf525a', '#eb6263'] as const
export const maxMetricHeight = 65_000

export function metricDomain(metric: Metric): number {
  return Math.max(Math.abs(metric.min ?? 0), Math.abs(metric.max ?? 0))
}

export function metricStyle(metric: Metric, value: number | null): { fill: string; height: number } {
  if (value === null || !Number.isFinite(value)) return { fill: missingColor, height: 0 }
  if (value === 0) return { fill: neutral, height: 0 }
  const extent = metricDomain(metric)
  const scaled = extent > 0 ? Math.min(Math.abs(value) / extent, 1) : 0
  const ramp = value < 0 ? red : blue
  const slot = Math.min(ramp.length - 1, Math.floor(scaled * ramp.length))
  return { fill: ramp[slot], height: scaled * maxMetricHeight }
}

export function legendMarks(metric: Metric): { label: string; fill: string }[] {
  const extent = metricDomain(metric)
  if (metric.min === null || metric.max === null) return [{ label: '无可用值', fill: missingColor }]
  const format = new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 7 })
  const one = format.format(extent / 3), two = format.format(extent * 2 / 3), max = format.format(extent)
  const negative = metric.min < 0 ? [
    { label: `−${max} 至 −${two}`, fill: red[2] }, { label: `(−${two}, −${one}]`, fill: red[1] },
    { label: `(−${one}, 0)`, fill: red[0] },
  ] : []
  const positive = metric.max > 0 ? [
    { label: `(0, ${one})`, fill: blue[0] }, { label: `[${one}, ${two})`, fill: blue[1] },
    { label: `${two} 至 ${max}`, fill: blue[2] },
  ] : []
  return [...negative, { label: '0', fill: neutral }, ...positive, { label: '缺测', fill: missingColor }]
}
