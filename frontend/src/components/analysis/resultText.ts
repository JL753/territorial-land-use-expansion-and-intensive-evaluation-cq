const numberFormat = new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 12 })

export function resultNumber(value: number | null): string {
  return value === null || !Number.isFinite(value) ? '缺测' : numberFormat.format(value)
}

export function periodLabel(year: number, start: number | null): string {
  return start === null ? String(year) : `${start}–${year}`
}
