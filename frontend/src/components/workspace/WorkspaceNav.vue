<script setup lang="ts">
import { useRouter } from 'vue-router'
import { utilityItems, workspaceNavigation } from './navigation'
import { useWorkspace } from './useWorkspace'

const { section, utility, link, atlasLink } = useWorkspace()
const router = useRouter()
const emit = defineEmits<{ navigate: [] }>()
function navigate(to:string) {
  void router.push(to)
  emit('navigate')
}
const paths = {
  '/':'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  '/map':'M3 5l6-3 6 3 6-3v17l-6 3-6-3-6 3z M9 2v17 M15 5v17',
  '/analysis':'M3 3v18h18 M7 16v-4 M12 16V9 M17 16V5 M6 8l6-4 3 1 5-3',
  '/data':'M3 6a9 4 0 1 0 18 0a9 4 0 1 0-18 0 M3 6v12a9 4 0 0 0 18 0V6 M3 12a9 4 0 0 0 18 0',
  '/reports':'M5 2h10l5 5v15H5z M14 2v6h6 M9 12h7 M9 16h5',
  '/assistant':'M10 3l2.6 7L19 13l-6.4 2.5L10 22l-2.6-6.5L1 13l6.4-3z M19 1v6 M16 4h6',
  31:'M4 6h7m4 0h5M4 12h2m4 0h10M4 18h10m4 0h2 M15 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M10 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M18 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  34:'M4 5h1m4 0h11M4 12h1m4 0h11M4 19h1m4 0h11',
}
</script>

<template>
  <a class="workspace-brand" :href="link('/')" aria-label="山城地研 GIS 首页" @click.prevent="navigate(link('/'))">
    <svg width="40" height="40" viewBox="0 0 44 44" aria-hidden="true"><rect width="44" height="44" rx="13" fill="#09685e"/><circle cx="31" cy="11.5" r="4" fill="#ffc374"/><path d="M4 28 16 9 24 22 28 17 40 31 28 23 23 28 16 18Z" fill="#f0fff7"/><path d="M5 32Q13 23 21 29T39 32Q30 39 20 33T5 32" fill="#80e4be"/></svg>
    <span class="workspace-brand-text">山城地研<small>LAND ATLAS</small></span>
  </a>
  <nav class="workspace-nav" aria-label="工作区">
    <a v-for="item in workspaceNavigation" :key="item.path" :href="link(item.path)" :title="item.title"
      :aria-label="item.title" :aria-current="!utility && item.path===section ? 'page' : undefined"
      @click.prevent="navigate(link(item.path))">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="paths[item.path]"/></svg>
      <span class="workspace-nav-text">{{ item.title }}</span>
    </a>
    <div class="workspace-nav-label" aria-hidden="true">工具与管理</div>
    <a v-for="item in utilityItems" :key="item.page" :href="atlasLink(item.page)" :title="item.title"
      :aria-label="item.title" :aria-current="utility===item.page ? 'page' : undefined"
      @click.prevent="navigate(atlasLink(item.page))">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="paths[item.page]"/></svg>
      <span class="workspace-nav-text">{{ item.title }}</span>
    </a>
  </nav>
</template>
