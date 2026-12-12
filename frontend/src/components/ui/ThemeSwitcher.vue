<script setup lang="ts">
import { themes, useThemeStore } from '../../stores/theme'
const theme = useThemeStore()
</script>

<template>
  <div class="theme-control">
    <span class="theme-dot" aria-hidden="true"></span>
    <select aria-label="工作区主题" :value="theme.selected" @change="theme.apply(($event.target as HTMLSelectElement).value)">
      <option v-for="preset in themes" :key="preset.id" :value="preset.id">{{ preset.label }}</option>
    </select>
  </div>
</template>

<style scoped>
.theme-control { display: flex; align-items: center; gap: .4rem; }
.theme-dot { flex: 0 0 auto; inline-size: .65rem; block-size: .65rem; background: var(--brand-500); border-radius: 50%; }
select { color: var(--text-body); background: var(--surface-field); border: 1px solid var(--line-strong); border-radius: var(--radius-sm); padding: .43rem .3rem; font: inherit; }
@media (max-width: 36rem) { .theme-dot { display: none; } }
</style>
