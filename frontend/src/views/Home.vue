<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useCatalogHeadStore } from '../stores/catalogHead'
import OverviewHero from '../components/overview/OverviewHero.vue'
import { useSelectionStore } from '../stores/selection'
import FirstRunGuide from '../components/library/FirstRunGuide.vue'
import OverviewSummary from '../components/overview/OverviewSummary.vue'
import ResearchReadiness from '../components/overview/ResearchReadiness.vue'
import RunFocus from '../components/atlas/RunFocus.vue'
import type { Run } from '../api/analysis'

const router = useRouter()
const catalog = useCatalogHeadStore()
const selection = useSelectionStore()
const chosen = ref<number>()
watch(() => catalog.head?.snapshot_id, () => { chosen.value = undefined })
function pick(list: Run[]) {
  return list.find(run => run.run_id === (chosen.value ?? (selection.snapshotId === catalog.head?.snapshot_id ? selection.runId : undefined))) ??
    list.find(run => run.kind === 'expansion' && run.available_years.length > 1) ?? list[0]
}
function startImport() { void router.push('/data') }
</script>
<template>
  <div class="overview-workspace">
    <h1 class="overview-title">研究总览</h1>
    <OverviewSummary v-slot="{published, pending, failed}">
      <OverviewHero :published="published" :pending="pending" :failed="Boolean(failed)" />
      <div v-if="published.length" class="run-picker">
        <label>查看已发布运行
          <select :value="pick(published)?.run_id" @change="chosen=Number(($event.target as HTMLSelectElement).value)">
            <option v-for="r of published" :key="r.run_id" :value="r.run_id">#{{r.run_id}}　{{r.title}}</option>
          </select>
        </label>
        <RouterLink :to="{path:'/reports',query:{snapshot_id:catalog.head?.snapshot_id}}">全部成果 ↗</RouterLink>
      </div>
      <RunFocus v-for="r of (pick(published)?[pick(published)!]:[])" :key="r.run_id" :run="r" />
      <div v-if="catalog.head?.revision===0" class="source-note">当前资料库为空。三维图集和归档问答使用独立的重庆实证成果，导入并发布数据后可查询自己的运行。</div>
      <FirstRunGuide v-if="catalog.head?.revision===0" @start="startImport" />
    </OverviewSummary>
    <ResearchReadiness />
  </div>
</template>
<style scoped>
.overview-workspace{display:grid;gap:1rem;grid-template-columns:minmax(0,1fr)}
.overview-title{margin:0;color:var(--text-heading);font-size:1.25rem}
.run-picker,.run-picker label{display:flex;align-items:center;gap:.72rem;flex-wrap:wrap;max-width:100%}
.source-note,.run-picker{font-size:.87rem;line-height:1.6;color:var(--text-muted)}
.run-picker a{color:var(--text-brand);margin-left:auto}
.run-picker select{background:var(--surface-card);color:var(--text-body);border:1px solid var(--line);padding:.48rem .64rem;border-radius:9px;max-width:100%}
</style>
