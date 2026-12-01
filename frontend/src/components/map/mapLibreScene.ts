import maplibreglWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { Map, setWorkerUrl, type GeoJSONSource, type StyleSpecification } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

setWorkerUrl(maplibreglWorkerUrl)
import { atlasBackground, emptyLayer, type AtlasLayer, type AtlasRenderer, type RendererEvents } from './atlas'

export function localMapStyle(): StyleSpecification {
  return {
    version: 8, sources: { atlas: { type: 'geojson', data: emptyLayer } },
    layers: [
      { id: 'background', type: 'background', paint: { 'background-color': atlasBackground } },
      { id: 'atlas-fill', type: 'fill', source: 'atlas', paint: { 'fill-color': ['get', 'fill'], 'fill-opacity': .92 } },
      { id: 'atlas-outline', type: 'line', source: 'atlas', paint: {
        'line-color': ['case', ['boolean', ['get', 'selected'], false], '#eefaff', '#71c9d6'],
        'line-width': ['case', ['boolean', ['get', 'selected'], false], 2.6, 1.1],
      } },
    ],
  }
}

export function createMapLibreScene(container: HTMLElement, events: RendererEvents): AtlasRenderer {
  let pending: AtlasLayer = emptyLayer, loaded = false
  const map = new Map({ container, style: localMapStyle(), attributionControl: false, renderWorldCopies: false,
    center: [104, 34], zoom: 3.15, pitch: 0, maxPitch: 0, maxZoom: 22,
    dragRotate: false, pitchWithRotate: false, touchPitch: false, canvasContextAttributes: { contextType: 'webgl2' },
    transformRequest(url) {
      if (new URL(url, location.href).origin !== location.origin) throw new Error('Map resources must be local')
      return { url }
    },
  })
  map.getCanvas().setAttribute('aria-label', 'MapLibre 二维地图画布')
  map.on('error', events.failed)
  map.getCanvas().addEventListener('webglcontextlost', events.failed)
  map.once('load', () => {
    loaded = true
    map.getSource<GeoJSONSource>('atlas')?.setData(pending)
    map.once('idle', events.ready)
  })
  map.on('click', 'atlas-fill', (event) => {
    const code: unknown = event.features?.[0]?.properties.region_code
    if (typeof code === 'string') events.pick(code)
  })
  map.on('mousemove', 'atlas-fill', (event) => {
    const text: unknown = event.features?.[0]?.properties.tooltip
    map.getCanvas().style.cursor = 'pointer'
    events.hover(typeof text === 'string' ? text : '')
  })
  map.on('mouseleave', 'atlas-fill', () => {
    map.getCanvas().style.cursor = ''
    events.hover('')
  })
  return {
    update(layer) { pending = layer; if (loaded) map.getSource<GeoJSONSource>('atlas')?.setData(layer) },
    fit(bounds) {
      if (!bounds) map.jumpTo({ center: [104, 34], zoom: 3.15 })
      else map.fitBounds(bounds, { padding: 32, maxZoom: 21, duration: 0 })
    },
    resize() { map.resize() },
    destroy() { map.getCanvas().removeEventListener('webglcontextlost', events.failed); map.remove() },
  }
}
