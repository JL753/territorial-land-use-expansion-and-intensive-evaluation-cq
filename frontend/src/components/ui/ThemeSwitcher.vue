<script setup lang="ts">
import { themes, useThemeStore, type ThemeId } from '../../stores/theme'
import { useWorkspace } from '../workspace/useWorkspace'
const theme = useThemeStore()
const { applyTheme } = useWorkspace()
const featured = ['forest','cyber','mountain-mist'] as const
</script>

<template>
  <div class="theme-control">
    <div class="theme-presets" role="group" aria-label="主题快捷选择">
      <button v-for="id in featured" :key="id" :aria-pressed="theme.selected === id" @click="applyTheme(id)">
        {{ themes.find(t => t.id === id)?.label }}
      </button>
    </div>
    <select aria-label="工作区主题" :title="theme.active.label" :value="theme.selected"
      @change="applyTheme(($event.target as HTMLSelectElement).value as ThemeId)">
      <option v-for="preset in themes" :key="preset.id" :value="preset.id">{{ preset.label }}</option>
    </select>
  </div>
</template>
