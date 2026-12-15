import { describe, expect, it } from 'vitest'
import type { TerrainGrid } from '../../api/library'
import { terrainHeightMeters } from './terrain'

function grid(overrides: Partial<TerrainGrid> = {}): TerrainGrid {
  return {
    surface_id: 1,
    product: 'fixture-dem',
    snapshot_id: 9,
    width: 2,
    height: 2,
    transform: [1, 0, 0, 0, -1, 2],
    bounds_wgs84: [0, 0, 2, 2],
    heights: [0, 10, 20, 30],
    vertical_unit: 'm',
    vertical_datum: 'EGM96',
    min_elevation: 0,
    max_elevation: 30,
    ...overrides,
  }
}

describe('DEM height sampling', () => {
  it('bilinearly samples a north-up WGS84 grid using pixel-centre coordinates', () => {
    const source = grid()
    expect(terrainHeightMeters(source, 0.5, 1.5)).toBeCloseTo(0)
    expect(terrainHeightMeters(source, 1, 1)).toBeCloseTo(15)
    expect(terrainHeightMeters(source, 1.5, 0.5)).toBeCloseTo(30)
  })

  it('converts feet to metres and renders relative relief from the minimum', () => {
    const source = grid({
      heights: [100, 110, 120, 130],
      vertical_unit: 'ft',
      min_elevation: 100,
      max_elevation: 130,
    })
    expect(terrainHeightMeters(source, 1.5, 0.5)).toBeCloseTo(9.144)
  })

  it('returns null outside the grid and for NoData-only cells', () => {
    expect(terrainHeightMeters(grid(), 5, 5)).toBeNull()
    expect(terrainHeightMeters(grid({ heights: [null, null, null, null] }), 1, 1)).toBeNull()
  })
})
