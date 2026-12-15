<script setup lang="ts">
import { onMounted, onScopeDispose, ref, watch } from 'vue'
import type { TerrainGrid } from '../../api/library'
import { layerBounds, type AtlasLayer, type AtlasRenderer, type RendererEvents, type SpatialMode } from './atlas'

const props = defineProps<{ mode: SpatialMode; layer: AtlasLayer; area: string; county: string | null; reset: number; terrain?: TerrainGrid | null }>()
const emit = defineEmits<{ failed: []; pick: [code: string] }>()
const host = ref<HTMLElement>()
const ready = ref(false), hover = ref('')
let renderer: AtlasRenderer | undefined, observer: ResizeObserver | undefined
let disposed = false, fitted = '', failed = false
const events: RendererEvents = {
  ready: () => { if (!disposed && !failed) ready.value = true },
  failed: () => { if (!disposed && !failed) { failed = true; emit('failed') } },
  pick: (code) => { if (!disposed && !failed) emit('pick', code) },
  hover: (text) => { if (!disposed && !failed) hover.value = text },
}

function update() {
  if (!renderer || failed) return
  try {
    hover.value = ''
    renderer.setTerrain?.(props.mode === '3d' ? props.terrain ?? null : null)
    renderer.update(props.layer)
    const focus = props.layer.features.find(({ properties }) => properties.region_code === props.county)
    const bounds = layerBounds(focus ? [focus] : props.layer.features)
    const key = `${props.area}:${focus?.properties.region_code ?? ''}:${props.reset}`
    if (fitted !== key && (bounds || !props.area || !fitted)) {
      renderer.fit(bounds, !!props.area)
      fitted = props.area && !bounds ? '' : key
    }
  } catch { events.failed() }
}

async function createRenderer() {
  if (props.mode === '2d') return (await import('./mapLibreScene')).createMapLibreScene
  const base = new URL(`${import.meta.env.BASE_URL}cesium/`, document.baseURI)
  if (base.origin !== location.origin) throw new Error('Cesium resources must be local')
  const globals = globalThis as typeof globalThis & { CESIUM_BASE_URL?: string }
  globals.CESIUM_BASE_URL = base.href
  return (await import('./cesiumScene')).createCesiumScene
}

onMounted(async () => {
  try {
    const create = await createRenderer()
    if (disposed || !host.value) return
    renderer = create(host.value, events)
    if (typeof ResizeObserver !== 'undefined') {
      observer = new ResizeObserver(() => renderer?.resize())
      observer.observe(host.value)
    }
    update()
  } catch { events.failed() }
})
watch(() => [props.layer, props.area, props.county, props.reset, props.terrain], update)
onScopeDispose(() => { disposed = true; observer?.disconnect(); renderer?.destroy() })
</script>

<template>
  <div class="map-surface" :data-map-renderer="mode" :data-map-ready="ready" :data-feature-count="layer.features.length">
    <div ref="host" class="map-host" role="region" :aria-label="mode === '3d' ? 'Cesium 三维地球' : 'MapLibre 二维地图'" />
    <p v-if="!ready" class="map-readout" role="status">正在初始化{{ mode === '3d' ? '三维地球' : '二维地图' }}…</p>
    <p v-else-if="hover" class="map-readout map-tooltip">{{ hover }}</p>
  </div>
</template>

<style scoped>
.map-surface { position: relative; height: clamp(18rem, 57svh, 48rem); background: var(--map-surface); color: var(--map-ink); color-scheme: light; }
.map-host { position: absolute; inset: 0; }
.map-readout { position: absolute; z-index: 1; left: .55rem; bottom: .6rem; margin: 0; padding: .4rem .65rem; background: rgb(255 255 255 / 94%); border: 1px solid #c6d7d5; color: #243c43; border-radius: var(--radius-sm); box-shadow: 0 5px 18px rgb(25 55 60 / 12%); pointer-events: none; }
.map-tooltip { white-space: pre-line; overflow-wrap: anywhere; max-width: 75%; }
</style>
