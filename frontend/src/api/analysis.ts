import type { Feature, MultiPolygon, Polygon } from 'geojson'
import { apiUrl, jsonPost, requestJson, requestRaw } from './http'

export type RunKind = 'expansion' | 'intensive' | 'association'
export type RunStatus = 'queued' | 'running' | 'succeeded' | 'failed'
export type RunStage = 'check_inputs' | 'compute' | 'publish'
export type Freshness = { status: 'same' | 'recompute' | 'incomparable'; reason: string }
export interface Metric {
  key: string
  label: string
  unit: string
  years: number[]
  min: number | null
  max: number | null
}
export interface Run {
  run_id: number
  job_id: string
  snapshot_id: number
  kind: RunKind
  title: string
  method_version: string
  parameters: Record<string, unknown>
  boundary_edition_id: number
  region_codes: string[]
  status: RunStatus
  stage: RunStage | '' | null
  completed: number
  total: number | null
  error: { code: string; message: string } | null
  created_at: string
  available_years: number[]
  metrics: Metric[]
  quality: Record<string, unknown>
  artifacts: Record<string, string>
  freshness: Freshness | null
}
export interface ResultRow {
  region_code: string
  year: number
  start_year: number | null
  metric: string
  value: number | null
  unit: string
  evidence_key: string
}
export interface Page<T> { count: number; next: number | string | null; results: T[] }
export interface RasterProduct { product: string; legend_digest: string; years: number[]; built_class: number }
export interface BoundaryEdition { id: number; label: string; vintage?: string; county_count: number }
export interface AreaBasis { product: string; legend_digest: string; built_class: number; method_version: string }
export interface DependencyRun {
  run_id: number; title: string; kind: 'expansion' | 'intensive'; years: number[]
  boundary_edition_id: number; region_codes: string[]; area_basis?: AreaBasis | null
}
export interface Template {
  kind: RunKind
  title: string
  method_version: string
  method_available: boolean
  parameters: Record<string, unknown>
}
export interface Availability {
  snapshot_id: number
  templates: { kind: RunKind; available: boolean; reasons: string[] }[]
  boundary_editions: BoundaryEdition[]
  raster_products: RasterProduct[]
  panel_years: number[]
  panel_indicators?: Indicator[]
  runs: DependencyRun[]
}
export type GroupId = number | 'province' | 'four_regions'
export interface Group {
  id: GroupId; name: string; version: number; source: { title: string; reference: string }
}
export interface SnapshotVersion { snapshot_id: number; created_at: string; revision: number; summary: string }
export interface ExpansionParameters {
  stock_only?: boolean
  boundary_edition_id: number; region_codes: string[]; years: number[]
  product: string; legend_digest: string; minimum_coverage: number
}
export type Indicator = 'population_resident' | 'gdp' | 'secondary' | 'tertiary' | 'fiscal_revenue'
export interface IntensiveParameters {
  boundary_edition_id: number; region_codes: string[]; years: number[]; area_run_id: number
  indicators: Indicator[]; weight_mode: 'entropy' | 'equal'; group_set_id: GroupId | null
  definitions?: Partial<Record<Indicator, string>>
}
export interface AssociationParameters {
  expansion_run_id: number; intensive_run_id: number; year: number; region_codes?: string[]; group_set_id: GroupId | null
}
export type RunParameterSet = ExpansionParameters | IntensiveParameters | AssociationParameters
export interface StartRun { kind: RunKind; snapshot_id: number; parameters: RunParameterSet }
export interface SchemeInput { name: string; kind: RunKind; parameters: RunParameterSet }
export interface Scheme extends SchemeInput { id: number; version: number }
export type ReplacementRuns = Partial<Record<'area_run_id' | 'expansion_run_id' | 'intensive_run_id', number>>
export type ExportFormat = 'csv' | 'geojson' | 'report' | 'zip'
export type RunReceipt = { run_id: number; job_id: string }
export interface RunListFilters {
  kind?: RunKind; snapshot_id?: number; status?: RunStatus; page?: number
  boundary_edition_id?: number; year?: number; region_code?: string; method_version?: string
}
export type RowFilters = { year?: number; metric?: string; region_code?: string; page?: number }
export type RegionLevel = 'province' | 'city' | 'county'
export type RegionShape = Polygon | MultiPolygon
export interface RegionProperties { region_code: string; name: string; level: RegionLevel; parent_code: string | null }
type GeoPage<P> = { type: 'FeatureCollection'; count: number; next: number | null; features: Feature<RegionShape, P>[] }
export type RegionsPage = GeoPage<RegionProperties> & {
  snapshot_id: number; boundary_edition_id: number | null; reason: string | null
  province_options: { region_code: string; name: string; has_geometry: boolean }[]
}
export type MapFeatureProperties = RegionProperties & Pick<ResultRow, 'year' | 'start_year' | 'metric' | 'value' | 'unit'> & {
  evidence_key: string | null
}
export type MapPage = GeoPage<MapFeatureProperties> & { run_id: number; snapshot_id: number; boundary_edition_id: number; year: number; metric: string }
export type MapFilters = { year: number; metric: string; parent?: string; page?: number }
export type Transition = {
  region_code: string; start_year: number; year: number; from_class: number; to_class: number; from_label: string; to_label: string
  count: number; area_km2: number; unit: string; coverage_status: string; evidence_key: string
}
export type AssociationPoint = { region_code: string; year: number; start_year: number; x: number; y: number; x_unit: string; y_unit: string; evidence_key: string }
export type RankRange = { region_code: string; year: number; min_rank: number; max_rank: number; evidence_key: string }
export interface QuadrantPoint { region_code: string; year: number; start_year: number; x: number; y: number; quadrant: 'HH' | 'HL' | 'LH' | 'LL'; label: string }
export interface QuadrantThresholds { x: number; y: number; method: 'median' }
export interface IndicatorCorrelation {
  year: number; indicator_a: string; indicator_a_label: string; indicator_b: string; indicator_b_label: string
  rho: number | null; n: number; reason: string | null; high_correlation: boolean
}
export interface AdjacencyDiagnostic {
  region_code: string
  start_year: number
  year: number
  adjacent_pixels: number | null
  non_adjacent_pixels: number | null
  unknown_adjacency_pixels: number | null
  known_gain_pixels: number | null
  adjacent_share_known: number | null
  unknown_share_total: number | null
  displacement_m: number | null
  bearing_deg: number | null
  evidence_key: string
}
export interface GlobalMoran {
  i: number | null
  expected_i: number | null
  p_value: number | null
  n: number
  reason: 'too_few_neighbors' | 'constant_input' | 'invalid_geometry' | null
}
export interface LocalLISA {
  region_code: string
  local_i: number
  z_score: number
  spatial_lag_z: number
  p_value: number
  q_value: number
  neighbors: number
  quadrant: 'HH' | 'HL' | 'LH' | 'LL'
  cluster: 'HH' | 'HL' | 'LH' | 'LL' | 'NS'
}
export interface SpatialVariable {
  global_moran: GlobalMoran
  local: LocalLISA[]
  islands: string[]
}
export interface SpatialAutocorrelation {
  available: boolean
  reason: 'invalid_geometry' | null
  weights: 'queen_contiguity_row_standardized'
  permutations: number
  alpha: number
  seed: number
  geometry_count: number
  expansion_intensity_pct: SpatialVariable
  intensive_score: SpatialVariable
}
export interface Charts {
  run_id: number; snapshot_id: number; series: ResultRow[]; ranking: ResultRow[]; transitions: Transition[]; scatter: AssociationPoint[]
  sensitivity: { combinations: number; rank_ranges: RankRange[] } | null
  association: { rho: number | null; n: number; reason: string | null; start_year: number; year: number; interpretation: string } | null
  groups: Record<string, unknown>[]
  indicator_correlations?: IndicatorCorrelation[]
  correlation_threshold?: number
  quadrants?: QuadrantPoint[]
  quadrant_thresholds?: QuadrantThresholds | null
  spatial_autocorrelation?: SpatialAutocorrelation | null
  adjacency?: AdjacencyDiagnostic[]
}
export interface RunEvidence {
  run_id: number; snapshot_id: number; method_version: string; evidence_key: string; details: Record<string, unknown>
  links: { run_id: number; evidence_key: string; role: string }[]
  inputs: { asset_sha256: string; location: Record<string, unknown>; source_snapshot: number; conversion: Record<string, unknown>; rule_version?: string; raw_text?: string; raw_unit?: string }[]
}

export function apiQuery(values: Record<string, string | number | undefined>): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined) query.set(key, String(value))
  }
  return query.size ? `?${query.toString()}` : ''
}

const runs = '/analysis/runs'
export const analysisApi = {
  templates: (signal?: AbortSignal) => requestJson<{ results: Template[] }>('/analysis/templates', { signal }),
  availability: (snapshotId: number, signal?: AbortSignal) =>
    requestJson<Availability>(`/analysis/availability${apiQuery({ snapshot_id: snapshotId })}`, { signal }),
  list: (filters: RunListFilters = {}, signal?: AbortSignal) =>
    requestJson<Page<Run>>(`${runs}${apiQuery({ ...filters })}`, { signal }),
  run: (runId: number, signal?: AbortSignal) => requestJson<Run>(`${runs}/${runId}`, { signal }),
  rows: (runId: number, filters: RowFilters, signal?: AbortSignal) =>
    requestJson<Page<ResultRow>>(`${runs}/${runId}/rows${apiQuery(filters)}`, { signal }),
  charts: (runId: number, county?: string, signal?: AbortSignal) =>
    requestJson<Charts>(`${runs}/${runId}/charts${apiQuery({ region_code: county })}`, { signal }),
  evidence: (runId: number, evidenceKey: string, signal?: AbortSignal) =>
    requestJson<RunEvidence>(`${runs}/${runId}/evidence${apiQuery({ evidence_key: evidenceKey })}`, { signal }),
  map: (runId: number, filters: MapFilters, signal?: AbortSignal) =>
    requestJson<MapPage>(`${runs}/${runId}/map${apiQuery(filters)}`, { signal }),
  regions: (filters: { snapshot_id: number; boundary_edition_id: number; level: RegionLevel; parent?: string; page?: number }, signal?: AbortSignal) =>
    requestJson<RegionsPage>(`/regions${apiQuery(filters)}`, { signal }),
  start: (body: StartRun, requestId: string, signal?: AbortSignal) =>
    requestJson<RunReceipt>(runs, jsonPost({ ...body, request_id: requestId }, signal)),
  rerun: (runId: number, snapshotId: number, replacement: ReplacementRuns, requestId: string, signal?: AbortSignal) =>
    requestJson<RunReceipt>(`${runs}/${runId}/rerun`, jsonPost({ snapshot_id: snapshotId, request_id: requestId,
      ...(Object.keys(replacement).length ? { replacement_runs: replacement } : {}) }, signal)),
  versions: (page: number, signal?: AbortSignal) => requestJson<Page<SnapshotVersion>>(`/library/versions${apiQuery({ page })}`, { signal }),
  schemes: (page: number, signal?: AbortSignal) => requestJson<Page<Scheme>>(`/analysis/schemes${apiQuery({ page })}`, { signal }),
  saveScheme: (scheme: SchemeInput, signal?: AbortSignal) => requestJson<Scheme>('/analysis/schemes', jsonPost(scheme, signal)),
  groups: (snapshot: number, boundary: number, signal?: AbortSignal) => requestJson<Page<Group>>(
    `/analysis/group-sets${apiQuery({ snapshot_id: snapshot, boundary_edition_id: boundary })}`, { signal }),
  exportUrl: (runId: number, format: ExportFormat) => apiUrl(`${runs}/${runId}/export/${format}`).href,
  report: async (runId: number, signal?: AbortSignal) => (await requestRaw(`${runs}/${runId}/export/report`, { signal })).text(),
}
