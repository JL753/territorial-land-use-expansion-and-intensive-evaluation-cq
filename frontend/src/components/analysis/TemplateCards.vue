<script setup lang="ts">
import type { Availability, RunKind, Template } from '../../api/analysis'

defineProps<{ templates: Template[]; availability: Availability | null; selected: RunKind }>()
defineEmits<{ select: [kind: RunKind] }>()
</script>

<template>
  <div class="template-list" role="group" aria-label="专题模板">
    <button v-for="(item, index) in templates" :key="item.kind" type="button" :aria-pressed="selected === item.kind"
      :data-template="item.kind" @click="$emit('select', item.kind)">
      <span class="ordinal" aria-hidden="true">0{{ index + 1 }}</span>
      <strong>{{ item.title }}</strong>
      <small>{{ item.method_version }}</small>
      <span v-if="availability && !availability.templates.find((entry) => entry.kind === item.kind)?.available">输入未齐</span>
    </button>
  </div>
</template>

<style scoped>
.template-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr)); gap: .65rem; }
.template-list button { display: grid; text-align: start; gap: .35rem; padding: .75rem 1rem; border-left-width: 3px; }
.template-list button[aria-pressed="true"] { border-color: var(--brand-500); background: var(--surface-selected); }
small, .ordinal { font: .76rem var(--font-mono); color: var(--text-muted); }
</style>
