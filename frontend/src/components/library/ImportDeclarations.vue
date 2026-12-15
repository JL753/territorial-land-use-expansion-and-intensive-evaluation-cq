<script setup lang="ts">
import { kindNames, type BoundaryItem } from '../../api/library'
import type { Draft } from './importDraft'

const props = defineProps<{ draft: Draft; peers: Draft[]; editions: BoundaryItem[]; disabled: boolean }>()
const fields = {
  region_code: '行政区代码', region_name: '县区名称', year: '统计年份', gdp: '地区生产总值',
  secondary: '二产增加值', population_resident: '常住人口', population_household: '户籍人口',
  gdp_per_capita: '人均地区生产总值', _skip: '跳过本列',
}
</script>

<template>
  <details class="asset-card" :open="!props.draft.inspection.kind || (props.draft.kind === 'raster' || props.draft.kind === 'terrain') || (props.draft.kind === 'panel' && !props.draft.boundary)">
    <summary>{{ props.draft.upload.filename }} <span class="muted">· {{ props.draft.inspection.format ?? '待识别' }} · 已归档</span></summary>
    <p v-for="hint in props.draft.inspection.hints" :key="hint" class="muted">{{ hint }}</p>
    <section v-if="props.draft.inspection.raster_preview" class="raster-preflight wide"
      :data-raster-hint="props.draft.inspection.raster_preview.classification_hint"
      aria-labelledby="raster-preflight-title">
      <header>
        <h3 id="raster-preflight-title">GeoTIFF 原件预检</h3>
        <span>{{ props.draft.inspection.raster_preview.sampling === 'decimated' ? '有界抽样 · 非全幅质检' : '预览' }}</span>
      </header>
      <dl>
        <div><dt>栅格尺寸</dt><dd>{{ props.draft.inspection.raster_preview.full_shape[1].toLocaleString() }} × {{ props.draft.inspection.raster_preview.full_shape[0].toLocaleString() }}</dd></div>
        <div><dt>数据类型 / 波段</dt><dd>{{ props.draft.inspection.raster_preview.dtype }} / {{ props.draft.inspection.raster_preview.band_count }}</dd></div>
        <div><dt>坐标系</dt><dd>{{ props.draft.inspection.raster_preview.crs ?? '未写入' }}</dd></div>
        <div><dt>像元分辨率</dt><dd>{{ props.draft.inspection.raster_preview.resolution.map(value => Number(value.toPrecision(6))).join(' × ') }}（CRS 单位）</dd></div>
        <div><dt>抽样值域</dt><dd>{{ props.draft.inspection.raster_preview.sample_min ?? '无有效像元' }} – {{ props.draft.inspection.raster_preview.sample_max ?? '无有效像元' }}</dd></div>
        <div><dt>NoData</dt><dd>{{ props.draft.inspection.raster_preview.nodata ?? '未声明' }}</dd></div>
        <div><dt>有效抽样像元</dt><dd>{{ props.draft.inspection.raster_preview.sample_valid_count.toLocaleString() }}</dd></div>
        <div><dt>抽样唯一值数量</dt><dd>{{ props.draft.inspection.raster_preview.sampled_unique_count }}</dd></div>
        <div v-if="props.draft.inspection.raster_preview.integer_band"><dt>抽样类别值</dt><dd>{{ props.draft.inspection.raster_preview.sample_unique_values.join('、') || '无' }}</dd></div>
      </dl>
      <p v-if="props.draft.inspection.raster_preview.classification_hint === 'no_valid_sample'" class="raster-preflight-warning" role="alert">
        抽样窗口内没有有效像元。请检查 NoData、数据掩膜和覆盖范围；当前不能据此判断它是分类栅格还是 DEM。
      </p>
      <p v-else-if="props.draft.inspection.raster_preview.classification_hint === 'continuous_or_many_values'" class="raster-preflight-warning" role="alert">
        抽样呈连续数值或类别值较多，可能是 DEM / 高程栅格。当前资料库仅支持整数分类栅格；请勿将高程数据作为土地覆盖类别导入。
      </p>
      <p v-else class="raster-preflight-note" role="note">抽样看起来像整数分类栅格候选。类别编码仍必须逐项对照该产品官方图例；此预检不替代后台全幅扫描。</p>
      <p v-if="!props.draft.inspection.raster_preview.crs" class="raster-preflight-warning" role="alert">原件没有 CRS 元数据。请先核实数据说明并填写坐标系，不要凭地图位置猜测。</p>
      <small>{{ props.draft.inspection.raster_preview.sampling_note }}；预览读取 {{ props.draft.inspection.raster_preview.sample_shape[1] }} × {{ props.draft.inspection.raster_preview.sample_shape[0] }} 个抽样像元。</small>
    </section>
    <fieldset class="library-fields" :disabled="props.disabled">
      <label>资料类型<select v-model="props.draft.kind"><option value="">请选择</option><option v-for="(label, kind) in kindNames" :key="kind" :value="kind">{{ label }}</option></select></label>
      <template v-if="props.draft.kind === 'boundary'">
        <label>区划版名称<input v-model="props.draft.editionLabel" maxlength="128" required></label>
        <label>区划适用年代<input v-model="props.draft.vintage" maxlength="16" placeholder="未知可留空"></label>
        <label>原始坐标系<input v-model="props.draft.crs" maxlength="128" placeholder="如 EPSG:4326；仅在已知时填写"></label>
        <label class="check"><input v-model="props.draft.gcj02" type="checkbox"> 已核实原件为 GCJ-02</label>
      </template>
      <template v-else-if="props.draft.kind === 'panel'">
        <label>统计面板的区划版<select v-model="props.draft.boundary" required>
          <option value="">先核对并选择</option>
          <optgroup v-if="props.editions.length" label="现有资料目录"><option v-for="edition in props.editions" :key="edition.edition_id" :value="String(edition.edition_id)">{{ edition.label }} · {{ edition.vintage ?? '年代未登记' }} · #{{ edition.edition_id }}</option></optgroup>
          <optgroup v-if="props.peers.some(item => item.kind === 'boundary')" label="本批区划原件"><option v-for="peer in props.peers.filter(item => item.kind === 'boundary')" :key="peer.upload.upload_id" :value="peer.upload.upload_id">{{ peer.upload.filename }}</option></optgroup>
        </select></label>
        <label>补充统一年份<input v-model.number="props.draft.year" type="number" min="1900" max="2100" placeholder="从原表自动提取；可留空"></label>
        <label>价格基础<select v-model="props.draft.price"><option value="">从原文识别</option><option value="nominal">当年价</option><option value="constant">不变价</option></select></label>
        <label v-if="props.draft.price === 'constant'">不变价基年<input v-model.number="props.draft.baseYear" type="number" min="1900" max="2100"></label>
        <label>人口类型<select v-model="props.draft.population"><option value="">从原文识别</option><option value="resident">常住</option><option value="household">户籍</option></select></label>
        <label>统计范围<select v-model="props.draft.scope"><option value="">从原文识别</option><option value="whole_region">全县（全区）</option><option value="urban">城镇</option><option value="urban_area">城区</option><option value="rural">农村</option><option value="built_up">建成区</option><option value="municipal_districts">市辖区</option></select></label>
        <label v-if="props.draft.year !== '' || props.draft.price || props.draft.population || props.draft.scope">上述人工声明的原文位置<input v-model="props.draft.source" maxlength="500" placeholder="公报、表号、工作表或附注位置"></label>
        <details v-if="props.draft.inspection.columns.length" class="wide">
          <summary>校对字段映射 / 跳过指定列</summary>
          <div class="library-fields">
            <label v-for="column in props.draft.inspection.columns" :key="column.index">
              {{ column.index + 1 }} 列 · {{ column.header || '空表头' }}
              <select v-model="props.draft.mapping[column.index]"><option value="">规则优先</option><option v-for="(name, key) in fields" :key="key" :value="key">{{ name }}</option></select>
            </label>
          </div>
        </details>
      </template>
      <template v-else-if="props.draft.kind === 'raster'">
        <label>产品名称<input v-model="props.draft.product" maxlength="64" required></label>
        <label>栅格年份<input v-model.number="props.draft.year" type="number" min="1900" max="2100" required></label>
        <label>不透水 / 建设用地代理类别<input v-model.number="props.draft.built" type="number" min="0" step="1" placeholder="未确定时留空"></label>
        <label>栅格原始坐标系<input v-model="props.draft.crs" maxlength="128" placeholder="留空则读取 GeoTIFF 元数据"></label>
        <label class="wide">分类字典（每行一条“编码=名称”）<textarea v-model="props.draft.classes" maxlength="6000" rows="4" placeholder="例如：8=不透水面；按产品真实编码填写"></textarea></label>
      </template>
      <template v-else-if="props.draft.kind === 'terrain'">
        <p class="wide muted">DEM 仅用于真实三维地形显示，不参与建设用地面积或扩张统计。建议上传已裁剪到研究区的单波段 GeoTIFF。</p>
        <label>DEM 产品名称<input v-model="props.draft.product" maxlength="64" required placeholder="如 Copernicus DEM GLO-30"></label>
        <label>数据年代 / 版本<input v-model="props.draft.vintage" maxlength="32" placeholder="如 2024_1 / 2000 / V4.1"></label>
        <label>原始坐标系<input v-model="props.draft.crs" maxlength="128" placeholder="留空读取 GeoTIFF 内嵌 CRS"></label>
        <label>高程垂直单位<select v-model="props.draft.verticalUnit" name="vertical_unit" required><option value="">请选择</option><option value="m">米（m）</option><option value="ft">英尺（ft）</option></select></label>
        <label>垂直高程基准<input v-model="props.draft.verticalDatum" maxlength="64" required placeholder="如 EGM96、EGM2008、WGS84 椭球高；未知请明确填写 unknown"></label>
        <label>来源数据集名称<input v-model="props.draft.sourceTitle" maxlength="255" required placeholder="官方数据集完整名称"></label>
        <label>官方来源链接<input v-model="props.draft.sourceUrl" maxlength="1000" placeholder="数据集详情页或 DOI"></label>
        <label>数据许可 / 使用条件<input v-model="props.draft.license" maxlength="255" required placeholder="按官方许可原文填写"></label>
      </template>
    </fieldset>
  </details>
</template>

<style scoped>
.raster-preflight { display:grid; gap:.6rem; margin:.75rem 0; padding:.85rem; border:1px solid var(--line); border-radius:var(--radius-md); background:var(--surface-field); }
.raster-preflight header { display:flex; justify-content:space-between; align-items:center; gap:.75rem; }
.raster-preflight h3 { margin:0; font-size:.9rem; color:var(--text-heading); }
.raster-preflight header span, .raster-preflight small { color:var(--text-muted); font-size:.72rem; }
.raster-preflight dl { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:.5rem; margin:0; }
.raster-preflight dl div { min-width:0; padding:.45rem .55rem; border:1px solid var(--line); border-radius:var(--radius-sm); background:var(--surface-card); }
.raster-preflight dt { color:var(--text-muted); font-size:.68rem; }
.raster-preflight dd { margin:.2rem 0 0; color:var(--text-body); font-size:.78rem; overflow-wrap:anywhere; font-variant-numeric:tabular-nums; }
.raster-preflight-warning, .raster-preflight-note { margin:0; padding:.55rem .65rem; border-radius:var(--radius-sm); font-size:.76rem; line-height:1.55; }
.raster-preflight-warning { color:var(--danger); background:color-mix(in srgb, var(--danger) 8%, transparent); }
.raster-preflight-note { color:var(--text-body); background:var(--surface-card); }
@media(max-width:48rem) { .raster-preflight dl { grid-template-columns:repeat(2,minmax(0,1fr)); } }
</style>
