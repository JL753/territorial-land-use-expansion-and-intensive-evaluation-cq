import {
  CustomHeightmapTerrainProvider,
  GeographicTilingScheme,
  Math as CesiumMath,
  Rectangle,
} from 'cesium'
import type { TerrainGrid } from '../../api/library'

function clamp(value: number, low: number, high: number): number {
  return Math.min(high, Math.max(low, value))
}

function sourcePixel(grid: TerrainGrid, longitude: number, latitude: number): [number, number] | null {
  const [a, b, c, d, e, f] = grid.transform
  const determinant = a * e - b * d
  if (!Number.isFinite(determinant) || Math.abs(determinant) < 1e-15) return null
  const dx = longitude - c, dy = latitude - f
  const column = ((dx * e - b * dy) / determinant) - 0.5
  const row = ((a * dy - d * dx) / determinant) - 0.5
  if (column < -0.5 || row < -0.5 || column > grid.width - 0.5 || row > grid.height - 0.5) return null
  return [clamp(column, 0, grid.width - 1), clamp(row, 0, grid.height - 1)]
}

function sampleGrid(grid: TerrainGrid, longitude: number, latitude: number): number | null {
  const pixel = sourcePixel(grid, longitude, latitude)
  if (!pixel) return null
  const [column, row] = pixel
  const left = Math.floor(column), top = Math.floor(row)
  const right = Math.min(grid.width - 1, left + 1), bottom = Math.min(grid.height - 1, top + 1)
  const dx = column - left, dy = row - top
  const cells: [number, number, number][] = [
    [left, top, (1 - dx) * (1 - dy)],
    [right, top, dx * (1 - dy)],
    [left, bottom, (1 - dx) * dy],
    [right, bottom, dx * dy],
  ]
  let total = 0, weight = 0
  for (const [x, y, factor] of cells) {
    const value = grid.heights[y * grid.width + x]
    if (value === null || !Number.isFinite(value) || factor <= 0) continue
    total += value * factor
    weight += factor
  }
  return weight > 0 ? total / weight : null
}

/**
 * DEM heights are rendered as relative relief from the minimum valid elevation.
 * The original vertical datum is retained as metadata and is not transformed to
 * the WGS84 ellipsoid; this value must not be used for absolute-height measurement.
 */
export function terrainHeightMeters(grid: TerrainGrid, longitude: number, latitude: number): number | null {
  const raw = sampleGrid(grid, longitude, latitude)
  if (raw === null) return null
  const factor = grid.vertical_unit === 'ft' ? 0.3048 : 1
  const minimum = grid.min_elevation * factor
  const maximum = Math.max(0, (grid.max_elevation - grid.min_elevation) * factor)
  return clamp(raw * factor - minimum, 0, maximum)
}

export function createTerrainProvider(grid: TerrainGrid): CustomHeightmapTerrainProvider {
  if (grid.width < 2 || grid.height < 2 || grid.heights.length !== grid.width * grid.height) {
    throw new Error('DEM 网格尺寸与高程数组不匹配。')
  }
  const [west, south, east, north] = grid.bounds_wgs84
  if (![west, south, east, north].every(Number.isFinite) || west >= east || south >= north) {
    throw new Error('DEM 的 WGS84 范围无效。')
  }
  const tilingScheme = new GeographicTilingScheme({
    rectangle: Rectangle.fromDegrees(west, south, east, north),
    numberOfLevelZeroTilesX: 1,
    numberOfLevelZeroTilesY: 1,
  })
  const cache = new Map<string, Float32Array>()
  return new CustomHeightmapTerrainProvider({
    width: grid.width,
    height: grid.height,
    tilingScheme,
    credit: grid.product + ' · ' + grid.vertical_datum,
    callback: (x, y, level) => {
      const key = level + '/' + x + '/' + y
      const cached = cache.get(key)
      if (cached) return cached
      const rectangle = tilingScheme.tileXYToRectangle(x, y, level)
      const tileWest = CesiumMath.toDegrees(rectangle.west)
      const tileEast = CesiumMath.toDegrees(rectangle.east)
      const tileSouth = CesiumMath.toDegrees(rectangle.south)
      const tileNorth = CesiumMath.toDegrees(rectangle.north)
      const values = new Float32Array(grid.width * grid.height)
      for (let row = 0; row < grid.height; row++) {
        const latitude = tileNorth - (tileNorth - tileSouth) * row / (grid.height - 1)
        for (let column = 0; column < grid.width; column++) {
          const longitude = tileWest + (tileEast - tileWest) * column / (grid.width - 1)
          values[row * grid.width + column] = terrainHeightMeters(grid, longitude, latitude) ?? 0
        }
      }
      if (cache.size >= 32) cache.clear()
      cache.set(key, values)
      return values
    },
  })
}
