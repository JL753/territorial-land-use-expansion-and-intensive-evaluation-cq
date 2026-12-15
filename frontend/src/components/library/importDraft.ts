import type { Declaration, Inspection, Kind } from '../../api/library'
import type { UploadStatus } from '../../api/uploadFile'

export interface Draft {
  upload: UploadStatus; inspection: Inspection; kind: Kind | ''
  boundary: string; editionLabel: string; vintage: string; crs: string; gcj02: boolean
  year: number | ''; product: string; classes: string; built: number | ''
  scope: string; population: string; price: string; baseYear: number | ''; source: string
  verticalUnit?: '' | 'm' | 'ft'; verticalDatum?: string; sourceTitle?: string; sourceUrl?: string; license?: string
  mapping: Record<number, string>
}

export function draftFor(upload: UploadStatus, inspection: Inspection, defaultBoundary: string): Draft {
  return {
    upload, inspection, kind: inspection.kind ?? '', boundary: defaultBoundary,
    editionLabel: inspection.declarations.edition_label ?? '', vintage: '', crs: '', gcj02: false,
    year: '', product: '', classes: '', built: '', scope: '', population: '', price: '', baseYear: '', source: '', mapping: {},
    verticalUnit: '', verticalDatum: '', sourceTitle: '', sourceUrl: '', license: '',
  }
}

function isYear(year: number | ''): year is number {
  return typeof year === 'number' && Number.isInteger(year) && year >= 1900 && year <= 2100
}

function classMap(text: string): Record<string, string> | null {
  const classes: Record<string, string> = {}
  for (const line of text.split(/\r?\n/).filter((entry) => entry.trim())) {
    const match = /^\s*(0|[1-9]\d{0,8})\s*=\s*(\S.*?)\s*$/.exec(line)
    if (!match || match[1] in classes) return null
    classes[match[1]] = match[2]
  }
  return Object.keys(classes).length >= 1 && Object.keys(classes).length <= 30 ? classes : null
}

function panelDeclaration(draft: Draft, peers: readonly Draft[]): Declaration | null {
  const numericBoundary = Number(draft.boundary)
  let selector: Partial<Declaration>
  if (Number.isSafeInteger(numericBoundary) && numericBoundary > 0) selector = { boundary_edition_id: numericBoundary }
  else if (peers.some((other) => other !== draft && other.kind === 'boundary' && other.upload.upload_id === draft.boundary)) {
    selector = { boundary_upload_id: draft.boundary }
  } else return null
  const fields: Partial<Declaration> = { ...selector }
  if (draft.year !== '') {
    if (!isYear(draft.year)) return null
    fields.year = draft.year
  }
  if (draft.scope) fields.scope = draft.scope
  if (draft.population) fields.population_type = draft.population
  if (draft.price) fields.price_basis = draft.price
  if (draft.price === 'constant') {
    if (!isYear(draft.baseYear)) return null
    fields.price_base_year = draft.baseYear
  }
  const declared = Object.keys(fields).filter((key) => !key.startsWith('boundary_'))
  if (declared.length) {
    if (!draft.source.trim()) return null
    fields.source_checked = Object.fromEntries(declared.map((key) => [key, draft.source.trim()]))
  }
  const mappings: Record<string, number> = {}
  const skipped: number[] = []
  for (const [index, field] of Object.entries(draft.mapping)) {
    if (!field) continue
    if (field === '_skip') skipped.push(Number(index))
    else if (field in mappings) return null
    else mappings[field] = Number(index)
  }
  return { kind: 'panel', ...fields, ...(Object.keys(mappings).length ? { mappings } : {}),
    ...(skipped.length ? { skip_columns: skipped } : {}),
  }
}

export function buildDeclaration(draft: Draft, peers: readonly Draft[]): Declaration | null {
  if (draft.kind === 'panel') return panelDeclaration(draft, peers)
  if (draft.kind === 'boundary' && draft.editionLabel.trim()) {
    return { kind: 'boundary', edition_label: draft.editionLabel.trim(), gcj02: draft.gcj02,
      ...(draft.crs.trim() ? { crs: draft.crs.trim() } : {}),
      ...(draft.vintage.trim() ? { vintage: draft.vintage.trim() } : {}),
    }
  }
  if (draft.kind === 'raster' && draft.product.trim() && isYear(draft.year)) {
    const classes = classMap(draft.classes)
    if (!classes || (draft.built !== '' && (!Number.isSafeInteger(draft.built) || !(draft.built in classes)))) return null
    return { kind: 'raster', product: draft.product.trim(), year: draft.year, classes,
      ...(draft.built !== '' ? { built_class: draft.built } : {}),
      ...(draft.crs.trim() ? { crs: draft.crs.trim() } : {}),
    }
  }
  if (draft.kind === 'terrain' && draft.product.trim() && draft.verticalUnit
    && draft.verticalDatum?.trim() && draft.sourceTitle?.trim() && draft.license?.trim()) {
    return { kind: 'terrain', product: draft.product.trim(), vertical_unit: draft.verticalUnit,
      vertical_datum: draft.verticalDatum.trim(), source_title: draft.sourceTitle.trim(),
      source_url: draft.sourceUrl?.trim() ?? '', license: draft.license.trim(),
      ...(draft.vintage.trim() ? { vintage: draft.vintage.trim() } : {}),
      ...(draft.crs.trim() ? { crs: draft.crs.trim() } : {}),
    }
  }
  return null
}
