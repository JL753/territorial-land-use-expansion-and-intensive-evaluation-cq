<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Availability, GroupId, Indicator, RasterProduct, RunKind, RunParameterSet, Scheme } from '../../api/analysis'
import { orderedYears } from '../../stores/selection'
import { comparableYears, covers, parseCounties } from './dependencies'
import GroupSelector from './GroupSelector.vue'

const props = defineProps<{ kind: RunKind; availability: Availability | null; submitting: boolean; blocked: boolean; scheme: Scheme | null }>()
const emit = defineEmits<{ run: [parameters: RunParameterSet]; save: [name: string, parameters: RunParameterSet] }>()
const boundary = ref<number | null>(null), legend = ref(''), years = ref<number[]>([]), coverage = ref(1)
const stockOnly = ref(false)
const areaId = ref<number | null>(null), expansionId = ref<number | null>(null), intensiveId = ref<number | null>(null)
const endYear = ref<number | null>(null), countyText = ref(''), schemeName = ref('')
const group = ref<GroupId | null>(null), weight = ref<'entropy' | 'equal'>('entropy')
const indicatorLabels: Record<Indicator, string> = {
  population_resident: '常住人口承载强度', gdp: '地均 GDP', secondary: '地均第二产业增加值',
  tertiary: '地均第三产业增加值', fiscal_revenue: '地均一般公共预算收入',
}
const allIndicators: Indicator[] = ['population_resident', 'gdp', 'secondary', 'tertiary', 'fiscal_revenue']
const coreIndicators: Indicator[] = ['population_resident', 'gdp', 'secondary']
const availableIndicators = computed(() => props.availability?.panel_indicators ?? coreIndicators)
function defaultIndicatorSelection(): Indicator[] {
  const preferred: Indicator[] = ['population_resident', 'secondary', 'tertiary']
  if (preferred.every((key) => availableIndicators.value.includes(key))) return preferred
  const core = coreIndicators.filter((key) => availableIndicators.value.includes(key))
  return core.length ? core : availableIndicators.value.slice(0, 2)
}
const unavailableIndicators = computed(() => indicators.value.filter((key) => !availableIndicators.value.includes(key)))
const indicators = ref<Indicator[]>([...coreIndicators])
const definitions = ref<Partial<Record<Indicator, string>>>({})
const products = computed(() => props.availability?.raster_products ?? [])
const editions = computed(() => props.availability?.boundary_editions.filter((edition) => edition.county_count > 0) ?? [])
const productKey = (product: RasterProduct) => `${product.product}:${product.legend_digest}:${product.built_class}`
const single = computed(() => stockOnly.value || product.value?.product === 'WorldCover-CQ-v100-v200-cross-section' || product.value?.years.length === 1)
const product = computed(() => products.value.find((item) => productKey(item) === legend.value))
const counties = computed(() => parseCounties(countyText.value))
const expansions = computed(() => (props.availability?.runs ?? []).filter((run) => run.kind === 'expansion'))
const intensives = computed(() => (props.availability?.runs ?? []).filter((run) => run.kind === 'intensive'))
const area = computed(() => expansions.value.find((run) => run.run_id === areaId.value))
const expansion = computed(() => expansions.value.find((run) => run.run_id === expansionId.value))
const matchingIntensives = computed(() => {
  const source = expansion.value, scope = counties.value
  return source && scope ? intensives.value.filter((run) => comparableYears(source, run, scope).length) : []
})
const intensive = computed(() => matchingIntensives.value.find((run) => run.run_id === intensiveId.value))
const options = computed(() => orderedYears(props.kind === 'expansion' ? product.value?.years ?? [] : props.kind === 'intensive'
  ? (area.value?.years ?? []).filter((year) => props.availability?.panel_years.includes(year))
  : expansion.value && intensive.value && counties.value ? comparableYears(expansion.value, intensive.value, counties.value) : []))
const edition = computed(() => props.kind === 'expansion' ? boundary.value : props.kind === 'intensive'
  ? area.value?.boundary_edition_id : intensive.value?.boundary_edition_id)

watch(() => [props.availability?.snapshot_id, props.scheme] as const, () => {
  if (!props.availability) return
  const params = props.scheme?.parameters
  boundary.value = params && 'boundary_edition_id' in params ? params.boundary_edition_id : editions.value[0]?.id ?? null
  if (params && 'legend_digest' in params) {
    const matched = products.value.find((item) => item.product === params.product && item.legend_digest === params.legend_digest
      && params.years.every((year) => item.years.includes(year)))
    legend.value = matched ? productKey(matched) : ''
  } else legend.value = products.value[0] ? productKey(products.value[0]) : ''
  years.value = params && 'years' in params ? [...params.years] : []
  stockOnly.value = !!(params && 'stock_only' in params && params.stock_only)
  coverage.value = params && 'minimum_coverage' in params ? params.minimum_coverage : 1
  areaId.value = params && 'area_run_id' in params ? params.area_run_id : null
  expansionId.value = params && 'expansion_run_id' in params ? params.expansion_run_id : null
  intensiveId.value = params && 'intensive_run_id' in params ? params.intensive_run_id : null
  endYear.value = params && 'year' in params ? params.year : null
  group.value = params && 'group_set_id' in params ? params.group_set_id : null
  indicators.value = params && 'indicators' in params ? [...params.indicators] : defaultIndicatorSelection()
  weight.value = params && 'weight_mode' in params ? params.weight_mode : 'entropy'
  definitions.value = params && 'definitions' in params ? params.definitions ?? {} : {}
  countyText.value = params?.region_codes?.join('，') ?? ''
  schemeName.value = props.scheme?.name ?? ''
}, { immediate: true })

const parameters = computed<RunParameterSet | null>(() => {
  const regionCodes = counties.value
  if (props.blocked || regionCodes === null) return null
  const chosen = orderedYears(years.value.filter((year) => options.value.includes(year)))
  if (props.kind === 'expansion') {
    if (boundary.value === null || !editions.value.some((item) => item.id === boundary.value) || !product.value
      || (single.value ? chosen.length !== 1 : chosen.length < 2) || !(coverage.value > 0 && coverage.value <= 1)) return null
    return { boundary_edition_id: boundary.value, product: product.value.product, legend_digest: product.value.legend_digest,
      ...(single.value ? { stock_only: true } : {}), years: chosen, minimum_coverage: coverage.value, region_codes: regionCodes }
  }
  if (props.kind === 'intensive') {
    const source = area.value
    if (!source || !chosen.length || !indicators.value.length || unavailableIndicators.value.length
      || !covers(source, regionCodes, chosen)) return null
    const set = Object.fromEntries(Object.entries(definitions.value).filter(([key]) => indicators.value.includes(key as Indicator)))
    return { boundary_edition_id: source.boundary_edition_id, area_run_id: source.run_id, years: chosen,
      region_codes: regionCodes.length ? regionCodes : [...source.region_codes], indicators: indicators.value,
      weight_mode: weight.value, group_set_id: group.value, ...(Object.keys(set).length ? { definitions: set } : {}) }
  }
  if (!expansion.value || !intensive.value || endYear.value === null || !options.value.includes(endYear.value)) return null
  return { expansion_run_id: expansion.value.run_id, intensive_run_id: intensive.value.run_id, year: endYear.value,
    ...(regionCodes.length ? { region_codes: regionCodes } : {}), group_set_id: group.value }
})
function submit() { if (parameters.value && !props.submitting) emit('run', parameters.value) }
function save() { if (parameters.value && !props.submitting && schemeName.value.trim()) emit('save', schemeName.value.trim(), parameters.value) }
</script>

<template>
  <form class="run-form" @submit.prevent="submit">
    <div class="research-controls">
      <template v-if="kind === 'expansion'">
        <label>边界版本 <select v-model="boundary" name="boundary_edition_id">
          <option :value="null" disabled>没有可用边界</option>
          <option v-for="item in editions" :key="item.id" :value="item.id">{{ item.label }} · #{{ item.id }}</option>
        </select></label>
        <label>分类产品 <select v-model="legend" name="legend_digest" @change="years = []; stockOnly = false">
          <option value="" disabled>没有可用栅格</option>
          <option v-for="item in products" :key="productKey(item)" :value="productKey(item)">{{ item.product }} · 类 {{ item.built_class }} · {{ item.legend_digest.slice(0, 8) }}</option>
        </select></label>
        <p v-if="product?.product === 'WorldCover-CQ-v100-v200-cross-section'" class="research-muted">WorldCover 两年算法版本不同，仅可分年计算建成类存量及承载强度。</p>
        <label v-else-if="product && product.years.length > 1" class="research-check"><input v-model="stockOnly" type="checkbox" name="stock_only" @change="years = []">只算单期存量</label>
        <label>最低有效覆盖（0–1）<input v-model.number="coverage" type="number" name="minimum_coverage" min="0" max="1" step="any" required></label>
      </template>
      <template v-else-if="kind === 'intensive'">
        <label>单期面积来源 <select v-model="areaId" name="area_run_id" @change="years = []; group = null">
          <option :value="null" disabled>选择同快照扩张运行</option>
          <option v-for="item in expansions" :key="item.run_id" :value="item.run_id">#{{ item.run_id }} · {{ item.title }}</option>
        </select></label>
        <label>估权方法 <select v-model="weight" name="weight_mode"><option value="entropy">熵权</option><option value="equal">等权</option></select></label>
      </template>
      <template v-else>
        <label>扩张来源 <select v-model="expansionId" name="expansion_run_id" @change="intensiveId = null; endYear = null; group = null">
          <option :value="null" disabled>选择扩张运行</option>
          <option v-for="item in expansions" :key="item.run_id" :value="item.run_id">#{{ item.run_id }} · {{ item.title }}</option>
        </select></label>
        <label>集约来源 <select v-model="intensiveId" name="intensive_run_id" @change="endYear = null; group = null">
          <option :value="null" disabled>选择与扩张来源兼容的集约运行</option>
          <option v-for="item in matchingIntensives" :key="item.run_id" :value="item.run_id">#{{ item.run_id }} · {{ item.title }}</option>
        </select></label>
      </template>
      <GroupSelector v-if="kind !== 'expansion' && availability && edition" :key="edition" v-model="group" :boundary="edition" :snapshot="availability.snapshot_id" />
      <label>限定区县代码（可选）<input v-model="countyText" name="region_codes" placeholder="6 位代码，以逗号分隔"></label>
    </div>
    <p v-if="counties === null" class="research-warning" role="alert">区县代码须为 6 位数字。</p>
    <p v-else-if="kind === 'intensive' && area && !covers(area, counties, [])" class="research-warning">部分已选区县不在面积来源的固定范围内。</p>
    <p v-if="kind === 'association' && expansion && !matchingIntensives.length" class="research-warning">没有区划、范围、面积口径与末年均兼容的集约运行。</p>
    <fieldset v-if="kind === 'intensive'">
      <legend>参与评价的指标</legend>
      <label v-for="key in allIndicators" :key="key" class="research-check"><input v-model="indicators" type="checkbox" :value="key" :disabled="!availableIndicators.includes(key)">{{ indicatorLabels[key] }}<span v-if="!availableIndicators.includes(key)">（当前快照缺件）</span></label>
      <p v-if="unavailableIndicators.length" class="research-warning">当前方案包含未入库指标，请补充统计面板或取消缺件指标后再运行。</p>
      <p class="research-muted">至少选择一项已入库指标。高相关指标只作诊断提示，不自动剔除；请结合定义和相关性结果判断是否重复表达。</p>
    </fieldset>
    <fieldset v-if="kind !== 'association'">
      <legend>{{ kind === 'expansion' ? (single ? '存量年份（仅选一期）' : '观测年份（至少两期，相邻所选期配对）') : '面积与面板共同期次' }}</legend>
      <label v-for="year in options" :key="year" class="research-check"><input v-model="years" type="checkbox" name="year" :value="year"> {{ year }}</label>
      <p v-if="!options.length">没有可选择的期次。</p>
    </fieldset>
    <div v-else class="research-controls end-year"><label>比较末年 <select v-model="endYear" name="year">
      <option :value="null" disabled>选择可比年份</option>
      <option v-for="year in options" :key="year" :value="year">{{ year }}</option>
    </select></label></div>
    <p class="research-muted">{{ kind === 'expansion' ? '留空使用所选边界版本的全部县。CLCD 不透水面是研究代理，不是法定建设用地。'
      : kind === 'intensive' ? '留空沿用面积来源的范围；后台以完整的单期正面积和可比面板筛选评价样本。'
      : '留空沿用集约运行的范围；关联为描述性分析，不作因果解释。' }}</p>
    <div class="research-actions">
      <button class="research-primary" type="submit" :disabled="!parameters || submitting">{{ submitting ? '正在提交…' : '提交研究任务' }}</button>
      <input v-model="schemeName" aria-label="方案名称" name="scheme_name" maxlength="128" placeholder="方案名称">
      <button type="button" :disabled="!parameters || !schemeName.trim() || submitting" @click="save">保存参数方案</button>
    </div>
  </form>
</template>

<style scoped>
fieldset { margin: 1rem 0; padding: .7rem .8rem; min-width: 0; border: 1px solid var(--line); border-radius: var(--radius-sm); }
.end-year { margin-top: 1rem; }
</style>
