<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { workspaceNavigation } from './navigation'

const router = useRouter()
const entries = computed(() => workspaceNavigation.filter(({ path }) => router.getRoutes().some((record) => record.path === path)))
const emit = defineEmits<{ navigate: [] }>()
function navigate(path: string) {
  void router.push(path)
  emit('navigate')
}
</script>

<template>
  <RouterLink class="workspace-brand" to="/" aria-label="山城地研 GIS 首页" @click.prevent="navigate('/')">
    <span class="workspace-mark" aria-hidden="true">
      <svg viewBox="0 0 36 36" fill="none" width="28" height="28"><path d="m18 3 14 8v14l-14 8-14-8V11l14-8Z"/><path d="m8 24 8-11 5 7 3-4 4 8M10 27h16M12 10h9"/></svg>
    </span>
    <span class="workspace-brand-text">山城地研 · GIS <small>LAND OBSERVATORY</small></span>
  </RouterLink>
  <p class="workspace-nav-label" aria-hidden="true">RESEARCH WORKSPACE</p>
  <nav class="workspace-nav" aria-label="工作区">
    <RouterLink v-for="item in entries" :key="item.path" :to="item.path" :title="item.title" @click.prevent="navigate(item.path)">
      <span class="workspace-nav-symbol" aria-hidden="true">{{ item.symbol }}</span><span class="workspace-nav-text">{{ item.title }}</span>
    </RouterLink>
  </nav>
</template>
