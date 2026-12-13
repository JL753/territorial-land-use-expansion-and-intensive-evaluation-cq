import { mount } from '@vue/test-utils'
import ImportDeclarations from '../components/library/ImportDeclarations.vue'
import type { Draft } from '../components/library/importDraft'

const draft: Draft = {
  upload: {
    upload_id: '00000000-0000-4000-8000-000000000001',
    filename: 'chongqing-dem.tif', byte_size: 2048, part_size: 1024,
    status: 'complete', received: [], asset_sha256: 'a'.repeat(64),
  },
  inspection: {
    kind: 'raster', format: 'geotiff', declarations: {}, columns: [],
    hints: ['抽稀采样仅供预览'], raster_preview: {
      type: 'raster', sampling: 'decimated', sampling_note: '抽样不是全幅校验',
      sample_shape: [256, 256], full_shape: [12000, 16000], dtype: 'float32', band_count: 1,
      integer_band: false, sample_unique_values: [], sampled_unique_count: 65536, sample_valid_count: 65536,
      sample_min: 120.5, sample_max: 2845.75, classification_hint: 'continuous_or_many_values',
      resolution: [30, 30], nodata: -9999, crs: 'EPSG:32648',
      bounds: { left: 100, bottom: 200, right: 300, top: 400 },
    },
  },
  kind: 'raster', boundary: '', editionLabel: '', vintage: '', crs: '', gcj02: false,
  year: '', product: '', classes: '', built: '', scope: '', population: '', price: '',
  baseYear: '', source: '', mapping: {},
}

it('shows bounded GeoTIFF metadata and prevents users mistaking continuous DEM values for land-cover classes', () => {
  const view = mount(ImportDeclarations, { props: { draft: structuredClone(draft), peers: [], editions: [], disabled: false } })
  try {
    const preflight = view.get('[data-raster-hint="continuous_or_many_values"]')
    expect(preflight.text()).toContain('16,000 × 12,000')
    expect(preflight.text()).toContain('float32')
    expect(preflight.text()).toContain('EPSG:32648')
    expect(preflight.text()).toContain('120.5 – 2845.75')
    expect(preflight.get('[role="alert"]').text()).toContain('DEM')
    expect(preflight.text()).toContain('请勿将高程数据作为土地覆盖类别导入')
    expect(preflight.text()).toContain('抽样不是全幅校验')
  } finally { view.unmount() }
})

it('keeps categorical rasters as candidates but still asks users to verify the official legend', () => {
  const candidate = structuredClone(draft)
  candidate.inspection.raster_preview = {
    ...candidate.inspection.raster_preview!,
    dtype: 'uint8', integer_band: true, sample_unique_values: [0, 1, 8], sampled_unique_count: 3, sample_valid_count: 65536,
    sample_min: 0, sample_max: 8, classification_hint: 'categorical_candidate',
  }
  const view = mount(ImportDeclarations, { props: { draft: candidate, peers: [], editions: [], disabled: false } })
  try {
    expect(view.get('[data-raster-hint="categorical_candidate"]').text()).toContain('官方图例')
    expect(view.findAll('[role="alert"]')).toHaveLength(0)
  } finally { view.unmount() }
})
