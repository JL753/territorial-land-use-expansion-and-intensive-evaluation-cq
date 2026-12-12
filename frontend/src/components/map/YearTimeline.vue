<script setup lang="ts">
import { ref, watchEffect } from 'vue'
import { nextYear } from '../../stores/selection'

const props = defineProps<{ years: readonly number[]; year: number | null }>()
const emit = defineEmits<{ change: [year: number] }>()
const playing = ref(false)
watchEffect((clean) => {
  if (!playing.value) return
  if (props.years.length < 2) { playing.value = false; return }
  const timer = window.setInterval(() => {
    const year = nextYear(props.year, props.years)
    if (year !== null) emit('change', year)
  }, 1900)
  clean(() => window.clearInterval(timer))
})
</script>

<template>
  <div class="map-timeline" role="group" aria-label="结果时间轴">
    <label>年份
      <select name="year" :value="year ?? ''" :disabled="!years.length" @change="emit('change', Number(($event.target as HTMLSelectElement).value))">
        <option v-if="!years.length" value="">无可用期次</option>
        <option v-for="option in years" :key="option" :value="option">{{ option }}</option>
      </select>
    </label>
    <button type="button" data-action="play-years" :disabled="years.length < 2" :aria-pressed="playing" @click="playing = !playing">
      {{ playing ? '暂停播放' : '播放期次' }}
    </button>
    <span class="research-muted">变化指标按区间末年选择，仅播放本指标的实际期次。</span>
  </div>
</template>

<style scoped>
.map-timeline { display: flex; align-items: center; flex-wrap: wrap; gap: .55rem; padding: .65rem; border-top: 1px solid var(--line); }
.map-timeline label { display: inline-flex; align-items: center; gap: .45rem; }
.map-timeline span { font-size: .83rem; }
</style>
