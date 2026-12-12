<script setup lang="ts">
import { computed, ref } from 'vue'
import { analysisApi, type ReplacementRuns, type Run } from '../../api/analysis'
import { comparableYears, covers, originalYears } from './dependencies'
import { useAnalysisQuery } from './useAnalysisQuery'

const props = defineProps<{ run: Run; activeSnapshot?: number; busy: boolean }>()
const emit = defineEmits<{ rerun: [snapshot: number, replacements: ReplacementRuns] }>()
const prepared = ref(false), areaId = ref<number | null>(null), intensiveId = ref<number | null>(null)
const { data, loading, problem, reload } = useAnalysisQuery((signal) =>
  prepared.value && props.activeSnapshot ? analysisApi.availability(props.activeSnapshot, signal) : null)
const freshnessText = { same: '输入一致', recompute: '有更新可重算', incomparable: '新旧不可比' }
const requiredYear = computed(() => typeof props.run.parameters.year === 'number' ? props.run.parameters.year : props.run.available_years[0])
const expansions = computed(() => (data.value?.runs ?? []).filter((item) => item.kind === 'expansion'
  && item.boundary_edition_id === props.run.boundary_edition_id && covers(item, props.run.region_codes,
    props.run.kind === 'intensive' ? originalYears(props.run) : [])))
const expansion = computed(() => expansions.value.find((item) => item.run_id === areaId.value))
const intensives = computed(() => {
  const source = expansion.value, year = requiredYear.value
  return !source || year === undefined ? [] : (data.value?.runs ?? []).filter((item) => item.kind === 'intensive'
    && comparableYears(source, item, props.run.region_codes).includes(year))
})
const activeProblem = computed(() => {
  if (!data.value) return ''
  if (!data.value.boundary_editions.some((edition) => edition.id === props.run.boundary_edition_id)) return '活动快照没有原运行指定的区划版本。'
  if (props.run.kind === 'expansion') {
    const { product, legend_digest: legend } = props.run.parameters
    return data.value.raster_products.some((item) => item.product === product && item.legend_digest === legend
      && originalYears(props.run).every((year) => item.years.includes(year))) ? '' : '活动快照没有原运行的全部产品期次和分类口径。'
  }
  if (!expansions.value.length) return '没有兼容的面积来源：须覆盖原运行的区划、区县和期次。'
  if (props.run.kind === 'association' && expansion.value && !intensives.value.length) return '没有与所选扩张来源同口径且覆盖原区县、末年的集约运行。'
  if (props.run.kind === 'intensive' && !originalYears(props.run).some((year) => data.value?.panel_years.includes(year))) return '活动快照没有原运行期次的面板。'
  return ''
})
const replacements = computed<ReplacementRuns | null>(() => {
  if (!data.value || activeProblem.value) return null
  if (props.run.kind === 'expansion') return {}
  if (!expansion.value) return null
  if (props.run.kind === 'intensive') return { area_run_id: expansion.value.run_id }
  const intensive = intensives.value.find((item) => item.run_id === intensiveId.value)
  return intensive ? { expansion_run_id: expansion.value.run_id, intensive_run_id: intensive.run_id } : null
})
function rerunActive() {
  if (!props.busy && props.activeSnapshot && replacements.value) emit('rerun', props.activeSnapshot, replacements.value)
}
</script>

<template>
  <section class="repro" aria-label="复算与版本状态">
    <p v-if="run.freshness" :class="run.freshness.status === 'same' ? 'research-muted' : 'research-warning'">
      <strong>{{ freshnessText[run.freshness.status] }}</strong> · {{ run.freshness.reason }}
    </p>
    <p class="research-muted">复算创建新的运行，不修改本次保存的成果和资料标识。</p>
    <div class="research-actions">
      <button type="button" :disabled="busy" @click="$emit('rerun', run.snapshot_id, {})">按原快照复算</button>
      <button v-if="activeSnapshot && activeSnapshot !== run.snapshot_id" type="button" data-action="prepare-rerun"
        :aria-expanded="prepared" @click="prepared = !prepared">按活动快照重算…</button>
    </div>
    <div v-if="prepared && activeSnapshot && activeSnapshot !== run.snapshot_id" class="repro-target">
      <p class="research-ident">目标活动快照 #{{ activeSnapshot }}</p>
      <p v-if="loading" role="status">正在核对可用输入…</p>
      <p v-if="problem" class="research-warning" role="alert">{{ problem }} <button type="button" @click="reload">重试</button></p>
      <p v-if="activeProblem" class="research-warning">{{ activeProblem }}</p>
      <div class="research-controls">
        <label v-if="run.kind !== 'expansion'">{{ run.kind === 'intensive' ? '替换的单期面积来源' : '替换的扩张来源' }}
          <select v-model="areaId" name="replacement_expansion" :disabled="!expansions.length" @change="intensiveId = null">
            <option :value="null">选择兼容运行</option>
            <option v-for="item in expansions" :key="item.run_id" :value="item.run_id">#{{ item.run_id }} · {{ item.title }}</option>
          </select>
        </label>
        <label v-if="run.kind === 'association'">替换的集约来源
          <select v-model="intensiveId" name="replacement_intensive" :disabled="!intensives.length">
            <option :value="null">选择兼容运行</option>
            <option v-for="item in intensives" :key="item.run_id" :value="item.run_id">#{{ item.run_id }} · {{ item.title }}</option>
          </select>
        </label>
      </div>
      <button type="button" class="research-primary" data-action="rerun-active" :disabled="!replacements || busy" @click="rerunActive">提交活动快照复算</button>
    </div>
  </section>
</template>

<style scoped>
.repro { border-top: 1px solid var(--line); margin-top: .85rem; padding-top: .3rem; }
.repro-target { border-left: 2px solid var(--brand-500); padding-left: .7rem; }
.repro-target button { margin-top: .45rem; }
</style>
