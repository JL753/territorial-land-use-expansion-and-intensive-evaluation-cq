<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import { useWorkspace } from '../components/workspace/useWorkspace'
import OverviewHero from '../components/overview/OverviewHero.vue'

const { archive, section, utility } = useWorkspace()
const ArchiveExplorer = defineAsyncComponent(() => import('../components/atlas/ArchiveExplorer.vue'))
</script>

<template>
  <OverviewHero v-if="archive && !utility && section === '/'" archive />
  <ArchiveExplorer v-if="archive" />
  <RouterView v-else />
</template>
