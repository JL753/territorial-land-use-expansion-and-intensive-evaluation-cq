<script setup lang="ts">
import { ref, useId } from 'vue'
import type { Run } from '../../api/analysis'
import UiButton from '../ui/UiButton.vue'
import UiDialog from '../ui/UiDialog.vue'

defineProps<{
  run: Run
  visual: boolean
  countyLayer: boolean
  terrainAvailable: boolean
  terrainLabel: string
  terrainStatus: string
}>()
const thematic = defineModel<boolean>({ required: true })
const terrain = defineModel<boolean>('terrain', { required: true })
const open = ref(false)
const drawerId = useId()
</script>

<template>
  <UiButton data-action="map-layer-drawer" aria-haspopup="dialog" :aria-controls="drawerId" :aria-expanded="open" @click="open = true">图层与范围</UiButton>
  <UiDialog :id="drawerId" v-model="open" title="图层与范围" placement="end">
    <p class="research-ident">运行 #{{ run.run_id }} · 快照 #{{ run.snapshot_id }} · 边界 #{{ run.boundary_edition_id }}</p>
    <p>地图使用该运行固定快照中的行政边界与 DEM，不加载在线底图或第三方服务。</p>
    <template v-if="visual">
      <div class="research-controls drawer-filters"><slot /></div>
      <label class="research-check">
        <input v-model="terrain" type="checkbox" name="terrain-layer" :disabled="!terrainAvailable">
        启用 DEM 真实地形
      </label>
      <p class="research-muted">{{ terrain ? '当前地形：' + terrainLabel + '。显示相对地形起伏和区县边界。' : terrainStatus }}</p>
      <label class="research-check">
        <input v-model="thematic" type="checkbox" name="thematic-layer" :disabled="!countyLayer || terrain">
        显示县级指标着色与三维拉伸
      </label>
      <p class="research-muted">{{ terrain ? '地形模式暂时隐藏指标拉伸；关闭 DEM 后恢复专题着色。' : countyLayer ? '关闭后只显示区划，指标数值、数据来源和结果表不变。' : '全国视角只显示省级区划；选择省级范围后可显示县级指标。' }}</p>
    </template>
    <p v-else class="research-muted">结果表模式不渲染地图图层；仍可核对同一运行的结果和区县证据。</p>
  </UiDialog>
</template>

<style scoped>
.drawer-filters { margin: 1rem 0 .75rem; }
</style>
