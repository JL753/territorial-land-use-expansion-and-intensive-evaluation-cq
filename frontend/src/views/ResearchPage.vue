<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import { useWorkspace } from '../components/workspace/useWorkspace'
import OverviewHero from '../components/overview/OverviewHero.vue'

const { archive, section, utility } = useWorkspace()
const ArchiveExplorer = defineAsyncComponent(() => import('../components/atlas/ArchiveExplorer.vue'))
const views = {
  '/': defineAsyncComponent(() => import('./Home.vue')),
  '/map': defineAsyncComponent(() => import('./MapPage.vue')),
  '/analysis': defineAsyncComponent(() => import('./AnalysisRoom.vue')),
  '/data': defineAsyncComponent(() => import('./DataCenter.vue')),
  '/assistant': defineAsyncComponent(() => import('./AssistantPage.vue')),
  '/reports': defineAsyncComponent(() => import('./ReportCenter.vue')),
}
</script>

<template>
  <OverviewHero v-if="archive && !utility && section === '/'" archive />
  <ArchiveExplorer v-if="archive" />
  <component v-else :is="views[section]" />
</template>
