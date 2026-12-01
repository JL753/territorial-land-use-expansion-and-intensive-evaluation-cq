import {
  Cartesian3, Color, EllipsoidTerrainProvider, Entity, HeadingPitchRange, Matrix4, PolygonHierarchy,
  ScreenSpaceEventHandler, ScreenSpaceEventType, Viewer,
} from 'cesium'
import 'cesium/Build/Cesium/Widgets/widgets.css'
import { atlasBackground, atlasBase, layerBounds, spanMeters, type AtlasFeature, type AtlasRenderer, type RendererEvents } from './atlas'
import { maxMetricHeight } from './metricStyle'

function ringPositions(ring: number[][], height: number): Cartesian3[] {
  return Cartesian3.fromDegreesArrayHeights(ring.flatMap(([lon, lat]) => [lon, lat, height]))
}

function addFeature(viewer: Viewer, feature: AtlasFeature, heightLimit: number, picks: Map<Entity, AtlasFeature>) {
  const { geometry, properties } = feature
  const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
  const height = properties.height * heightLimit / maxMetricHeight
  const base = 0.2
  for (const rings of polygons) {
    const [shell, ...holes] = rings
    if (!shell || shell.length < 4) continue
    const body = viewer.entities.add({ polygon: {
      hierarchy: new PolygonHierarchy(ringPositions(shell, 0), holes.map((ring) => new PolygonHierarchy(ringPositions(ring, 0)))),
      height: base,
      extrudedHeight: height > 0 ? Math.max(base, height) : undefined,
      material: Color.fromCssColorString(properties.fill).withAlpha(properties.selected ? 1 : .9),
    } })
    picks.set(body, feature)
    for (const ring of rings) {
      const edge = viewer.entities.add({ polyline: {
        positions: ringPositions(ring, Math.max(base, height) + .15),
        width: properties.selected ? 3 : 1.3,
        material: Color.fromCssColorString(properties.selected ? '#eefaff' : '#71c9d6'),
      } })
      picks.set(edge, feature)
    }
  }
}

export function createCesiumScene(container: HTMLElement, events: RendererEvents): AtlasRenderer {
  const viewer = new Viewer(container, {
    baseLayer: false, baseLayerPicker: false, terrainProvider: new EllipsoidTerrainProvider(), geocoder: false,
    skyBox: false, skyAtmosphere: false, animation: false, timeline: false, fullscreenButton: false, homeButton: false,
    vrButton: false, projectionPicker: false, navigationHelpButton: false, infoBox: false, selectionIndicator: false,
    sceneModePicker: false, scene3DOnly: true, shouldAnimate: false, requestRenderMode: true,
    maximumRenderTimeChange: Infinity, showRenderLoopErrors: false, msaaSamples: 1,
  })
  const scene = viewer.scene
  scene.backgroundColor = Color.fromCssColorString(atlasBackground)
  scene.globe.baseColor = Color.fromCssColorString(atlasBase)
  scene.globe.showGroundAtmosphere = false
  scene.globe.enableLighting = false
  scene.fog.enabled = false
  const canvas = scene.canvas
  canvas.setAttribute('aria-label', 'Cesium 三维地图画布')
  const picks = new Map<Entity, AtlasFeature>()
  const handler = new ScreenSpaceEventHandler(canvas)
  const at = (position: Parameters<typeof scene.pick>[0]) => {
    const hit = scene.pick(position) as { id?: unknown } | undefined
    return hit?.id instanceof Entity ? picks.get(hit.id) : undefined
  }
  handler.setInputAction((event: ScreenSpaceEventHandler.PositionedEvent) => {
    const hit = at(event.position)
    if (hit) events.pick(hit.properties.region_code)
  }, ScreenSpaceEventType.LEFT_CLICK)
  handler.setInputAction((event: ScreenSpaceEventHandler.MotionEvent) => {
    const hit = at(event.endPosition)
    canvas.style.cursor = hit ? 'pointer' : ''
    events.hover(hit?.properties.tooltip ?? '')
  }, ScreenSpaceEventType.MOUSE_MOVE)
  const stopDefaultClick = viewer.screenSpaceEventHandler
  stopDefaultClick.removeInputAction(ScreenSpaceEventType.LEFT_CLICK)
  stopDefaultClick.removeInputAction(ScreenSpaceEventType.LEFT_DOUBLE_CLICK)
  const clearHover = () => events.hover('')
  canvas.addEventListener('pointerleave', clearHover)
  canvas.addEventListener('webglcontextlost', events.failed)
  const stopError = scene.renderError.addEventListener(events.failed)
  const stopReady = scene.postRender.addEventListener(() => { stopReady(); events.ready() })

  return {
    update(layer) {
      const bounds = layerBounds(layer.features)
      // Cap height by the fixed geographic extent so small counties stay navigable.
      const limit = bounds ? Math.min(maxMetricHeight, Math.max(1, spanMeters(bounds) * .16)) : maxMetricHeight
      const entities = viewer.entities
      entities.suspendEvents()
      try {
        entities.removeAll()
        picks.clear()
        for (const feature of layer.features) addFeature(viewer, feature, limit, picks)
      } finally { entities.resumeEvents() }
      scene.requestRender()
    },
    fit(bounds, local) {
      if (!bounds) viewer.camera.setView({ destination: Cartesian3.fromDegrees(104, 34, 8_000_000) })
      else {
        const [w, s, e, n] = bounds
        const center = Cartesian3.fromDegrees((w + e) / 2, (s + n) / 2)
        const range = Math.max(220, spanMeters(bounds) * (local ? 1.65 : 1.5))
        viewer.camera.lookAt(center, new HeadingPitchRange(0, local ? -Math.PI / 3 : -Math.PI / 2, range))
        viewer.camera.lookAtTransform(Matrix4.IDENTITY)
      }
      scene.requestRender()
    },
    resize() { viewer.resize(); scene.requestRender() },
    destroy() {
      canvas.removeEventListener('pointerleave', clearHover)
      canvas.removeEventListener('webglcontextlost', events.failed)
      stopReady(); stopError(); handler.destroy(); picks.clear(); viewer.destroy()
    },
  }
}
