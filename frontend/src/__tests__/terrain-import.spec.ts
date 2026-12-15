import { mount } from '@vue/test-utils'
import ImportDeclarations from '../components/library/ImportDeclarations.vue'
import { buildDeclaration, type Draft } from '../components/library/importDraft'

it('requires explicit DEM vertical unit, datum, provenance and license', () => {
  const draft = {
    kind: 'terrain', product: 'Copernicus DEM GLO-30', verticalUnit: 'm',
    verticalDatum: 'EGM2008', sourceTitle: 'Copernicus DEM GLO-30',
    sourceUrl: 'https://dataspace.copernicus.eu/', license: 'Copernicus WorldDEM-30 licence',
    vintage: '2024_1', crs: 'EPSG:4326',
  } as Draft
  expect(buildDeclaration(draft, [])).toEqual({
    kind: 'terrain', product: 'Copernicus DEM GLO-30', vertical_unit: 'm',
    vertical_datum: 'EGM2008', source_title: 'Copernicus DEM GLO-30',
    source_url: 'https://dataspace.copernicus.eu/', license: 'Copernicus WorldDEM-30 licence',
    vintage: '2024_1', crs: 'EPSG:4326',
  })
  expect(buildDeclaration({ ...draft, verticalDatum: '' }, [])).toBeNull()
})

it('exposes the DEM declaration fields separately from categorical land-cover classes', () => {
  const draft = {
    kind: 'terrain', upload: { filename: 'chongqing-dem.tif' },
    inspection: { kind: 'raster', format: 'GeoTIFF', hints: [], columns: [], declarations: {} },
    verticalUnit: '', verticalDatum: '', sourceTitle: '', sourceUrl: '', license: '',
  } as unknown as Draft
  const view = mount(ImportDeclarations, {
    props: { draft, peers: [], editions: [], disabled: false },
  })
  try {
    expect(view.text()).toContain('DEM 仅用于真实三维地形显示')
    expect(view.get('select[name="vertical_unit"]').text()).toContain('米（m）')
    expect(view.findAll('textarea')).toHaveLength(0)
    expect(view.find('input[placeholder*="EGM96"]').exists()).toBe(true)
  } finally { view.unmount() }
})
