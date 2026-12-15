import type { Feature, FeatureCollection } from 'geojson'
import type { RegionLevel, RegionShape } from '../../api/analysis'
import type { TerrainGrid } from '../../api/library'

export type MapMode = '3d' | '2d' | 'table'
export type SpatialMode = Exclude<MapMode, 'table'>
export type AtlasProperties = {
  region_code: string; name: string; level: RegionLevel; fill: string; height: number; selected: boolean; tooltip: string
}
export type AtlasFeature = Feature<RegionShape, AtlasProperties>
export type AtlasLayer = FeatureCollection<RegionShape, AtlasProperties>
export const emptyLayer: AtlasLayer = { type: 'FeatureCollection', features: [] }
// Local light cartographic canvas: no third-party tile service or external network requests.
export const atlasBackground = '#eaf1ef'
export const atlasBase = '#f5f8f5'
export const atlasBoundaryFill = '#d0e0dc'
export type Bounds = [west: number, south: number, east: number, north: number]

export function layerBounds(features: AtlasFeature[]): Bounds | null {
  let west = Infinity, south = Infinity, east = -Infinity, north = -Infinity
  for (const feature of features) {
    const polygons = feature.geometry.type === 'Polygon' ? [feature.geometry.coordinates] : feature.geometry.coordinates
    for (const polygon of polygons) for (const [lon, lat] of polygon[0] ?? []) {
      west = Math.min(west, lon); south = Math.min(south, lat)
      east = Math.max(east, lon); north = Math.max(north, lat)
    }
  }
  return Number.isFinite(west) ? [west, south, east, north] : null
}

export function spanMeters([west, south, east, north]: Bounds): number {
  return 111_200 * Math.hypot((east - west) * Math.cos((north + south) * Math.PI / 360), north - south)
}

export interface AtlasRenderer {
  update(layer: AtlasLayer): void
  setTerrain?(grid: TerrainGrid | null): void
  fit(bounds: Bounds | null, local: boolean): void
  resize(): void
  destroy(): void
}
export interface RendererEvents {
  ready(): void
  failed(): void
  pick(code: string): void
  hover(text: string): void
}

export function hasWebGL2(): boolean {
  if (typeof window.WebGL2RenderingContext === 'undefined') return false
  try {
    const context = document.createElement('canvas').getContext('webgl2')
    if (!context || context.isContextLost()) return false
    context.getExtension('WEBGL_lose_context')?.loseContext()
    return true
  } catch { return false }
}
