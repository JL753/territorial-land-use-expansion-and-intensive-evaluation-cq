<script setup lang="ts">
import { computed, ref, watchEffect } from 'vue'
import { nextYear, orderedYears } from '../../stores/selection'

const props = defineProps<{ years: readonly number[]; year: number | null }>()
const emit = defineEmits<{ change: [year: number] }>()
const playing = ref(false)
const ordered = computed(() => orderedYears(props.years))
const position = computed(() => Math.max(0, ordered.value.indexOf(props.year ?? -1)))
function seek(index: number) { const year = ordered.value[index]; if (year !== undefined) emit('change', year) }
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
    <div v-if="ordered.length > 1" class="timeline-seek">
      <button type="button" aria-label="上一期" :disabled="position === 0" @click="seek(position - 1)">‹</button>
      <input type="range" aria-label="选择结果期次" :aria-valuetext="String(year ?? ordered[position])" min="0" :max="ordered.length - 1" :value="position" @input="seek(Number(($event.target as HTMLInputElement).value))">
      <button type="button" aria-label="下一期" :disabled="position === ordered.length - 1" @click="seek(position + 1)">›</button>
      <small>{{ ordered[0] }} — {{ ordered[ordered.length - 1] }}</small>
    </div>
    <span class="research-muted">变化指标按区间末年选择，仅播放本指标的实际期次。</span>
  </div>
</template>

<style scoped>
.map-timeline { display: flex; align-items: center; flex-wrap: wrap; gap: .55rem; padding: .65rem; border-top: 1px solid var(--line); }
.map-timeline label { display: inline-flex; align-items: center; gap: .45rem; }
.map-timeline span { font-size: .83rem; }
.timeline-seek { display: flex; flex: 1 1 14rem; align-items: center; gap: .4rem; min-width: 0; }
.timeline-seek input { flex: 1; min-width: 3rem; padding: 0; }
.timeline-seek small { white-space: nowrap; color: var(--text-muted); }
</style>
