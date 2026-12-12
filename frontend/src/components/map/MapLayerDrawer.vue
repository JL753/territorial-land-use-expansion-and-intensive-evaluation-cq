<script setup lang="ts">
import { ref, useId } from 'vue'
import type { Run } from '../../api/analysis'
import UiButton from '../ui/UiButton.vue'
import UiDialog from '../ui/UiDialog.vue'

defineProps<{ run: Run; visual: boolean; countyLayer: boolean }>()
const thematic = defineModel<boolean>({ required: true })
const open = ref(false)
const drawerId = useId()
</script>

<template>
  <UiButton data-action="map-layer-drawer" aria-haspopup="dialog" :aria-controls="drawerId" :aria-expanded="open" @click="open = true">图层与范围</UiButton>
  <UiDialog :id="drawerId" v-model="open" title="图层与范围" placement="end">
    <p class="research-ident">运行 #{{ run.run_id }} · 快照 #{{ run.snapshot_id }} · 边界 #{{ run.boundary_edition_id }}</p>
    <p>地图使用该运行的固定行政边界，不加载在线底图。</p>
    <template v-if="visual">
      <div class="research-controls drawer-filters"><slot /></div>
      <label class="research-check"><input v-model="thematic" type="checkbox" name="thematic-layer" :disabled="!countyLayer">显示县级指标着色与三维拉伸</label>
      <p class="research-muted">{{ countyLayer ? '关闭后只显示区划，指标数值、数据来源和结果表不变。' : '全国视角只显示省级区划；选择省级范围后可显示县级指标。' }}</p>
    </template>
    <p v-else class="research-muted">结果表模式不渲染地图图层；仍可核对同一运行的结果和区县证据。</p>
  </UiDialog>
</template>

<style scoped>
.drawer-filters { margin: 1rem 0 .75rem; }
</style>
