<script setup lang="ts">
import { ref, watch } from 'vue'
import { catalogPage, kindNames, libraryApi, type Kind, type CatalogItems, type CatalogPage, type Original, type Page } from '../../api/library'
import { useLibraryPage } from './useLibraryPage'
import EvidenceDetails from './EvidenceDetails.vue'
import PageControls from './PageControls.vue'

const props = defineProps<{ snapshotId: number | null; epoch: number }>()
const kind = ref<Kind | 'original'>('panel')
const year = ref<number | ''>('')
type TableData = CatalogPage<CatalogItems[Kind]> | Page<Original>
const { data, busy, problem, page, refresh } = useLibraryPage<TableData>((page, signal) => {
  void props.epoch
  if (kind.value === 'original') return libraryApi.originals(page, signal)
  return catalogPage(kind.value, { page, year: (kind.value === 'panel' || kind.value === 'raster') && year.value !== '' ? year.value : null, snapshot_id: props.snapshotId }, signal)
})
watch([kind, year, () => props.snapshotId], () => { page.value = 1 }, { flush: 'sync' })
</script>

<template>
  <section aria-labelledby="library-catalog-title">
    <h2 id="library-catalog-title">标准资料与原件</h2>
    <div class="library-actions">
      <label>资料视图 <select v-model="kind"><option v-for="(name, key) in kindNames" :key="key" :value="key">{{ name }}</option><option value="original">归档原件</option></select></label>
      <label v-if="kind === 'panel' || kind === 'raster'">统计年份 <input v-model.number.lazy="year" type="number" min="1900" max="2100" placeholder="全部年份"></label>
      <span v-if="data && 'snapshot_id' in data" class="library-tag">快照 #{{ data.snapshot_id }}</span>
      <button type="button" :disabled="busy" @click="refresh">刷新</button>
    </div>
    <p v-if="busy" role="status">正在读取资料…</p>
    <p v-else-if="problem" role="alert" class="library-warning">{{ problem }}</p>
    <template v-else-if="data">
      <p v-if="'coverage' in data" class="muted">
        <span v-if="'regions' in data.coverage">{{ data.coverage.regions }} 个地区 · {{ data.coverage.facts }} 条已核验选值 · {{ data.coverage.indicators }} 类指标</span>
        <span v-else-if="'scenes' in data.coverage">{{ data.coverage.scenes }} 个栅格场景（分幅数不等于县域有效覆盖率）</span>
        <span v-else-if="'surfaces' in data.coverage">{{ data.coverage.surfaces }} 个 DEM 高程表面</span>
        <span v-else>{{ data.coverage.editions }} 个边界版本</span>
        <span v-if="Array.isArray(data.coverage.years) && data.coverage.years.length"> · {{ data.coverage.years.join('、') }} 年</span>
      </p>
      <p v-if="!data.results.length" class="muted">{{ kind === 'original' ? '还没有归档原件。' : '此快照与筛选条件下没有对应资料；不是零值。' }}</p>
      <div v-else class="library-table">
        <table>
          <caption class="sr-only">已核验资料和归档原件</caption>
          <thead><tr><th scope="col">记录</th><th scope="col">年代 / 数量</th><th scope="col">统计口径或覆盖</th><th scope="col">原件与证据</th></tr></thead>
          <tbody>
            <template v-for="row in data.results" :key="'fact_id' in row ? `panel-${row.fact_id}` : 'edition_id' in row ? `boundary-${row.edition_id}` : 'scene_id' in row ? `raster-${row.scene_id}` : 'surface_id' in row ? `terrain-${row.surface_id}` : row.sha256">
              <tr v-if="'fact_id' in row">
                <th scope="row">{{ row.region_name || row.region_code }}<br><code>{{ row.region_code }}</code></th>
                <td>{{ row.year }} 年<br>{{ row.value }} {{ row.unit }}</td>
                <td>{{ row.indicator_name }}<br><span class="muted">{{ row.boundary_label }}</span><details v-if="Object.keys(row.definition).length"><summary>定义</summary><pre>{{ JSON.stringify(row.definition, null, 2) }}</pre></details></td>
                <td><EvidenceDetails :items="row.evidence" /></td>
              </tr>
              <tr v-else-if="'edition_id' in row">
                <th scope="row">{{ row.label }} #{{ row.edition_id }}</th><td>{{ row.vintage ?? '未登记年代' }}</td>
                <td>{{ row.county_count }} 个县级要素 / {{ row.feature_count }} 个要素</td><td><EvidenceDetails :items="row.evidence" /></td>
              </tr>
              <tr v-else-if="'scene_id' in row">
                <th scope="row">{{ row.product }} · #{{ row.scene_id }}</th><td>{{ row.year }} 年 · {{ row.tile_count }} 幅</td>
                <td>{{ row.crs }}<br>{{ row.built_class === null ? '目标类别未声明' : `目标类别 ${row.built_class} · ${row.classes[row.built_class] ?? ''}` }}</td><td><EvidenceDetails :items="row.evidence" /></td>
              </tr>
              <tr v-else-if="'surface_id' in row">
                <th scope="row">{{ row.product }} · #{{ row.surface_id }}</th>
                <td>{{ row.vintage ?? '年代未登记' }}<br>{{ row.width.toLocaleString() }} × {{ row.height.toLocaleString() }}</td>
                <td>{{ row.crs }}<br>{{ row.min_elevation }}–{{ row.max_elevation }} {{ row.vertical_unit }} · {{ row.vertical_datum }}<br><span class="muted">{{ row.source_title }} · {{ row.license }}</span></td>
                <td><a v-if="row.source_url" :href="row.source_url" target="_blank" rel="noopener noreferrer">来源 ↗</a> <EvidenceDetails :items="row.evidence" /></td>
              </tr>
              <tr v-else>
                <th scope="row">{{ row.filename ?? '历史归档（未登记原名）' }}</th><td>{{ row.byte_size.toLocaleString() }} B<br>{{ new Date(row.created_at).toLocaleString() }}</td>
                <td><code class="digest">{{ row.sha256 }}</code></td><td><a :href="libraryApi.fileHref(row.sha256)" download>下载原件</a></td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <PageControls v-model:page="page" :count="data.count" :next="data.next" />
    </template>
  </section>
</template>
