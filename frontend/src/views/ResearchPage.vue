<script setup lang="ts">
import { useRoute } from 'vue-router'
import { computed, defineAsyncComponent } from 'vue'
import { useWorkspace } from '../components/workspace/useWorkspace'
import OverviewHero from '../components/overview/OverviewHero.vue'

const { archive, section, utility } = useWorkspace()
const route=useRoute()
const showIndicators=computed(()=>archive.value && section.value==='/' && !utility.value && route.query.panel==='indicators')
const IndicatorExplorer=defineAsyncComponent(()=>import('../components/atlas/IndicatorExplorer.vue'))
const ArchiveExplorer = defineAsyncComponent(() => import('../components/atlas/ArchiveExplorer.vue'))
</script>

<template>
  <IndicatorExplorer v-if="showIndicators" />
  <OverviewHero v-if="archive && !showIndicators && !utility && section === '/'" archive />
  <ArchiveExplorer v-if="archive" v-show="!showIndicators" />
  <RouterView v-else />
</template>
