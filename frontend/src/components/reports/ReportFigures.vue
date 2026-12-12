<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import type { Run, RunKind } from '../../api/analysis'
import { projectRunSelection, type SelectionFocus } from '../../stores/selection'
import UiButton from '../ui/UiButton.vue'

const ResultCharts = defineAsyncComponent(() => import('../analysis/ResultCharts.vue'))
const props = defineProps<{ run: Run }>()
const preferred: Record<RunKind, string> = {
  expansion: 'net_area_km2', intensive: 'topsis_score', association: 'association_topsis_score',
}
const open = ref(false)
const focus = ref(projectRunSelection(props.run, { metric: preferred[props.run.kind] }))
const counties = computed(() => [...props.run.region_codes].sort())

function pick(next: Partial<SelectionFocus>) {
  focus.value = projectRunSelection(props.run, { ...focus.value, ...next })
}
</script>

<template>
  <div class="report-figures">
    <UiButton data-action="report-charts" :aria-expanded="open" :aria-controls="`report-figures-${run.run_id}`" @click="open = !open">
      {{ open ? '收起结果图表' : '展开结果图表' }}
    </UiButton>
    <div :id="`report-figures-${run.run_id}`" v-show="open">
      <template v-if="open">
        <p class="research-muted">图表取自同一运行的已登记结果。趋势保留全部期次，所选年份用于分年排行和地图定位。</p>
        <ResultCharts :run="run" :focus="focus" choose-metric @pick="pick">
          <template #filters>
            <label>图表区县 <select name="figure-county" :value="focus.regionCode ?? ''"
              @change="pick({ regionCode: ($event.target as HTMLSelectElement).value || null })">
              <option value="">不限定区县</option>
              <option v-for="county in counties" :key="county" :value="county">{{ county }}</option>
            </select></label>
          </template>
        </ResultCharts>
      </template>
    </div>
  </div>
</template>

<style scoped>
.report-figures { min-width: 0; margin-top: .8rem; }
.report-figures p { margin: .75rem 0 .45rem; font-size: .87rem; }
</style>
