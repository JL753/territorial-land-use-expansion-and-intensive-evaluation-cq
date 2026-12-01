import type { DependencyRun, Run } from '../../api/analysis'

export function parseCounties(value: string): string[] | null {
  const codes = value.trim().split(/[\s,，;；]+/).filter(Boolean)
  return codes.every((code) => /^\d{6}$/.test(code)) ? [...new Set(codes)].sort() : null
}

export function covers(run: DependencyRun, counties: readonly string[], years: readonly number[]): boolean {
  const scope = new Set(run.region_codes)
  return counties.every((code) => scope.has(code)) && years.every((year) => run.years.includes(year))
}

export function matchingAreaBasis(expansion: DependencyRun, intensive: DependencyRun): boolean {
  const a = expansion.area_basis, b = intensive.area_basis
  return !!a && !!b && a.product === b.product && a.legend_digest === b.legend_digest
    && a.built_class === b.built_class && a.method_version === b.method_version
}

export function comparableYears(expansion: DependencyRun, intensive: DependencyRun, counties: string[]): number[] {
  if (expansion.boundary_edition_id !== intensive.boundary_edition_id || !matchingAreaBasis(expansion, intensive)) return []
  const scope = counties.length ? counties : intensive.region_codes
  if (!covers(expansion, scope, []) || !covers(intensive, scope, [])) return []
  const start = Math.min(...expansion.years)
  return expansion.years.filter((year) => year > start && intensive.years.includes(year))
}

export function originalYears(run: Run): number[] {
  const raw = run.parameters.years
  return Array.isArray(raw) ? raw.filter((year): year is number => typeof year === 'number' && Number.isInteger(year)) : run.available_years
}
