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
