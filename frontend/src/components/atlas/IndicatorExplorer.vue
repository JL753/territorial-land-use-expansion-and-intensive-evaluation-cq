<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useAnalysisQuery } from '../analysis/useAnalysisQuery'
import IndicatorBoard from './IndicatorBoard.vue'
import { archivedIndicators } from './indicators'

const route=useRoute()
const {data,problem,reload}=useAnalysisQuery(archivedIndicators)
</script>
<template>
  <div class="explorer">
    <header>
      <div><small>重庆图集　 /　 2011 — 2023</small>
        <h1>区县指标库</h1>
        <p v-if="data">{{Object.keys(data.names).length}} 个区县 · {{data.fields.length}} 项指标　按来源和可用年份查询</p>
      </div>
      <RouterLink :to="{path:'/',query:{...route.query,panel:undefined}}">返回总览</RouterLink>
    </header>
    <IndicatorBoard v-if="data" :data="data" :initial-code="String(route.query.county||'500101')" :initial-year="Number(route.query.year)" />
    <p v-else-if="problem" role="alert">无法加载固定指标，请检查登录状态和研究数据文件。<button @click="reload">重新读取</button></p>
    <p v-else role="status">读取统计年鉴和遥感结果…</p>
    <details><summary>数据出处与使用限制</summary>
      <p>年鉴采用全区县统计。经济指标使用当年价，跨年差额未扣除价格变动。人均 GDP 由人口与地区生产总值计算。</p>
      <div class="books">
        <a href="https://tjj.cq.gov.cn/cslm/tjsjzl/202407/P020240729555433330909.pdf" target="_blank" rel="noopener">重庆统计年鉴 2021 ↗</a>
        <a href="https://tjj.cq.gov.cn/cslm/tjsjzl/202407/P020240729560210334832.pdf" target="_blank" rel="noopener">2022 年版 ↗</a>
        <a href="https://tjj.cq.gov.cn/cslm/tjsjzl/202409/P020240913359957568424.pdf" target="_blank" rel="noopener">2023 年版 ↗</a>
      </div>
      <p>年度建成类来自 Esri、Impact Observatory 与 Microsoft 的 IO Annual LULC v02。ESA WorldCover（© ESA，CC BY 4.0）采用 2020 v100 和 2021 v200 的裁剪重采样结果。建成类不代表法定用地。集约评价中的地均指标由区县全域统计量除以相应产品的入评建成类面积得到。</p>
    </details>
  </div>
</template>
<style scoped>
.explorer{min-width:0}
header{padding:1.2rem 1.5rem;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:1rem;border-radius:var(--radius-md);background:linear-gradient(105deg,#062844 5%,#064656df 60%,#09244450),url(/atlas/peninsula.jpg) center 48%/cover;color:#fff;margin-bottom:1rem}
header h1{font-size:1.75rem;color:#fff;margin:.35rem 0}
header p{font-size:.88rem;margin:0}
header small{color:#adffec;letter-spacing:.12em}
header a,button{border:1px solid #ffffff80;color:white;background:#092342cf;padding:.55rem .85rem;border-radius:.6rem;text-decoration:none;cursor:pointer}
details{padding:.8rem 1rem;font-size:.88rem;line-height:1.7;background:var(--surface-card);border:1px solid var(--line);border-radius:var(--radius-md)}
summary{cursor:pointer}
.books{display:flex;gap:1.2rem;flex-wrap:wrap}
.books a{color:var(--text-brand)}
</style>
