import { atlasBackground, atlasBase, atlasBoundaryFill } from '../components/map/atlas'
import { legendMarks, metricStyle, missingColor } from '../components/map/metricStyle'

it('uses a local light cartographic canvas with legible missing-value styling', () => {
  expect(atlasBackground).toBe('#eaf1ef')
  expect(atlasBase).toBe('#f5f8f5')
  expect(atlasBoundaryFill).toBe('#d0e0dc')
  expect(missingColor).toBe('#d6e2df')
  const metric = { key: 'net_area_km2', label: '净增面积', unit: 'km²', years: [2020], min: -3, max: 6 }
  expect(metricStyle(metric, null)).toEqual({ fill: missingColor, height: 0 })
  expect(metricStyle(metric, 0).height).toBe(0)
  expect(legendMarks(metric).at(-1)).toEqual({ label: '缺测', fill: missingColor })
})
