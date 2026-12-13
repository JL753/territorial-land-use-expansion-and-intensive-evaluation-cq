<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useCatalogHeadStore } from '../stores/catalogHead'
import FirstRunGuide from '../components/library/FirstRunGuide.vue'

const router = useRouter()
const catalog = useCatalogHeadStore()
function startImport() { void router.push('/data') }
import GeoScene from '../components/map/GeoScene.vue'
import OverviewSummary from '../components/overview/OverviewSummary.vue'
import ResearchReadiness from '../components/overview/ResearchReadiness.vue'
import PageHeading from '../components/ui/PageHeading.vue'
</script>

<template>
  <div class="overview-workspace">
    <PageHeading kicker="RESEARCH OVERVIEW / 00" title="研究总览" description="从活动资料出发，核对建设用地扩张、集约利用与关联分析的固定成果。" />
    <FirstRunGuide v-if="catalog.head?.revision === 0" @start="startImport" />
    <OverviewSummary />
    <ResearchReadiness />
    <GeoScene overview />
  </div>
</template>

<style scoped>
.overview-workspace { display: grid; gap: var(--space-md); }
</style>
