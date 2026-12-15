import { apiUrl, jsonPost, requestJson } from './http'

export const kindNames = { panel: '统计面板', boundary: '行政边界', raster: '分类栅格', terrain: 'DEM 高程地形' } as const
export type Kind = keyof typeof kindNames
export interface Page<T> { results: T[]; count: number; next: number | null }
export interface RasterPreview {
  type: 'raster'
  sampling: 'decimated'
  sampling_note: string
  sample_shape: [number, number]
  full_shape: [number, number]
  dtype: string
  band_count: number
  integer_band: boolean
  sample_unique_values: number[]
  sampled_unique_count: number
  sample_valid_count: number
  sample_min: number | null
  sample_max: number | null
  classification_hint: 'categorical_candidate' | 'continuous_or_many_values' | 'no_valid_sample'
  resolution: [number, number]
  nodata: number | null
  crs: string | null
  bounds: { left: number; bottom: number; right: number; top: number }
}
export interface Inspection {
  kind: Kind | null
  format: string | null
  declarations: { edition_label?: string }
  columns: { index: number; header: string; unit: string }[]
  hints: string[]
  raster_preview: RasterPreview | null
}
export interface Declaration {
  kind: Kind
  boundary_edition_id?: number
  boundary_upload_id?: string
  edition_label?: string
  vintage?: string
  crs?: string
  gcj02?: boolean
  year?: number
  product?: string
  classes?: Record<string, string>
  built_class?: number
  vertical_unit?: 'm' | 'ft'
  vertical_datum?: string
  source_title?: string
  source_url?: string
  license?: string
  parent_code?: string
  price_basis?: string
  price_base_year?: number
  population_type?: string
  scope?: string
  source_checked?: Record<string, string>
  mappings?: Record<string, number>
  skip_columns?: number[]
}
export interface Evidence {
  id: number
  asset_sha256: string
  location: Record<string, unknown>
  raw_text: string
  raw_unit: string
  conversion: string
  rule_version: string
}
interface WithEvidence { evidence: Evidence[] }
export interface PanelItem extends WithEvidence {
  fact_id: number; region_code: string; region_name: string; boundary_label: string; boundary_edition_id: number;
  year: number; indicator_name: string; indicator_key: string; value: string; unit: string; definition: Record<string, unknown>
}
export interface BoundaryItem extends WithEvidence {
  edition_id: number; label: string; vintage: string | null; digest: string; feature_count: number; county_count: number
}
export interface RasterItem extends WithEvidence {
  scene_id: number; product: string; year: number; built_class: number | null; tile_count: number; crs: string;
  classes: Record<string, string>; nodata: number | null
}
export interface TerrainItem extends WithEvidence {
  surface_id: number; product: string; vintage: string | null; crs: string; width: number; height: number
  bounds_wgs84: [number, number, number, number]; vertical_unit: 'm' | 'ft'; vertical_datum: string
  min_elevation: number; max_elevation: number; mean_elevation: number; valid_pixels: number
  source_title: string; source_url: string; license: string; asset_sha256: string
}
export interface TerrainGrid {
  surface_id: number; product: string; snapshot_id: number; width: number; height: number
  transform: [number, number, number, number, number, number]
  bounds_wgs84: [number, number, number, number]; heights: (number | null)[]
  vertical_unit: 'm' | 'ft'; vertical_datum: string; min_elevation: number; max_elevation: number
}
export interface CatalogItems { panel: PanelItem; boundary: BoundaryItem; raster: RasterItem; terrain: TerrainItem }
export interface CatalogPage<T> extends Page<T> { snapshot_id: number; coverage: Record<string, number | number[]> }
export interface Original { sha256: string; filename: string | null; byte_size: number; created_at: string }
export interface Candidate extends WithEvidence { fact_id: number; value_text: string | null; evidence_ids: number[] }
export interface Conflict {
  conflict_id: number; region_code: string; boundary_label: string; year: number; indicator_key: string; unit: string;
  current: Candidate | null; candidates: Candidate[]; applicable: boolean
}
export interface ConflictPage extends Page<Conflict> { snapshot_id: number; revision: number }
export interface Snapshot { snapshot_id: number; revision: number }
export interface Version extends Snapshot {
  actor: string | null; action: string | null; summary: string; created_at: string; last_activated_revision: number
}
export interface VersionPage extends Page<Version>, Snapshot { rollback_target_id: number | null }
interface DiffFact { key_digest: string; value: string; unit: string; year: number; indicator_key: string; region_code: string; evidence_ids: number[]; previous?: DiffFact }
interface Difference<T> { added: T[]; removed: T[] }
export interface VersionDiff {
  panel: Difference<DiffFact> & { revised: DiffFact[]; sources_changed: DiffFact[] }
  boundaries: Difference<number>; rasters: Difference<number>; terrain: Difference<number>; periods: Difference<number[]>
}
export interface ImportManifest { request_id: string; upload_ids: string[]; declarations: Record<string, Declaration>; reapply?: boolean; expected_revision?: number }
export interface BatchTicket { batch_id: number; job_id: string | null }
export interface BatchIssue { upload_id?: string; code: string; reason?: string; message?: string; detail?: Record<string, unknown> }
export interface Batch extends BatchTicket {
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'rejected'
  summary: Record<string, unknown>
  issues: { issues?: BatchIssue[]; pending?: BatchIssue[]; basis_snapshot_id?: number }
  result_snapshot_id: number | null
  upload_ids: string[]
  created_at: string
  can_reopen: boolean
  can_retry: boolean
}
export interface Job {
  job_id: string; stage: string; status: Batch['status']; completed: number; total: number | null;
  error?: { code: string; message: string } | null
}

type Query = Record<string, string | number | null | undefined>

export function query(params: Query) {
  const result = new URLSearchParams()
  for (const [key, val] of Object.entries(params)) if (val !== null && val !== undefined) result.set(key, String(val))
  return result.toString()
}

export function catalogPage<K extends Kind>(kind: K, params: Query = {}, signal?: AbortSignal) {
  return requestJson<CatalogPage<CatalogItems[K]>>(`/library/catalog?${query({ ...params, kind })}`, { signal })
}

export const libraryApi = {
  inspect: (id: string, signal?: AbortSignal) => requestJson<Inspection>(`/library/uploads/${encodeURIComponent(id)}/inspect`, { signal }),
  originals: (page: number, signal?: AbortSignal) => requestJson<Page<Original>>(`/library/assets?page=${page}`, { signal }),
  fileHref: (sha: string) => apiUrl(`/library/assets/${encodeURIComponent(sha)}/download`).pathname,
  queue: (payload: ImportManifest, signal?: AbortSignal) => requestJson<BatchTicket>('/library/imports', jsonPost(payload, signal)),
  batch: (id: number, signal?: AbortSignal) => requestJson<Batch>(`/library/imports/${id}`, { signal }),
  imports: (page: number, signal?: AbortSignal) => requestJson<Page<Batch>>(`/library/imports/history?page=${page}`, { signal }),
  retry: (id: number, signal?: AbortSignal) => requestJson<BatchTicket>(`/library/imports/${id}/retry`, { method: 'POST', signal }),
  job: (id: string, signal?: AbortSignal) => requestJson<Job>(`/jobs/${encodeURIComponent(id)}`, { signal }),
  conflicts: (page: number, signal?: AbortSignal) => requestJson<ConflictPage>(`/library/conflicts?page=${page}`, { signal }),
  resolve: (conflictId: number, body: { decision: 'accept' | 'exclude'; candidate_id: number; reason: string; expected_revision: number }, signal?: AbortSignal) =>
    requestJson<Snapshot>(`/library/conflicts/${conflictId}/resolve`, jsonPost(body, signal)),
  versions: (page: number, signal?: AbortSignal) => requestJson<VersionPage>(`/library/versions?page=${page}`, { signal }),
  compare: (snapshot: number, other: number, signal?: AbortSignal) =>
    requestJson<VersionDiff>(`/library/versions/${snapshot}/diff?other=${other}`, { signal }),
  terrainGrid: (surfaceId: number, snapshotId: number, maxDimension = 257, signal?: AbortSignal) =>
    requestJson<TerrainGrid>(`/library/terrain/${surfaceId}/grid?${query({ snapshot_id: snapshotId, max_dimension: maxDimension })}`, { signal }),
  activate: (snapshot: number, expected_revision: number, signal?: AbortSignal) =>
    requestJson<Snapshot>(`/library/versions/${snapshot}/activate`, jsonPost({ expected_revision }, signal)),
  rollback: (expected_revision: number, signal?: AbortSignal) =>
    requestJson<Snapshot>('/library/versions/rollback', jsonPost({ expected_revision }, signal)),
}
