<script setup lang="ts">
withDefaults(defineProps<{ kicker: string; title: string; description?: string; level?: 1 | 2 }>(), { level: 1 })
</script>

<template>
  <header class="page-heading">
    <div>
      <p class="folio">{{ kicker }}</p>
      <component :is="`h${level}`" class="title">{{ title }}</component>
      <p v-if="description" class="lead">{{ description }}</p>
    </div>
    <div v-if="$slots.actions" class="heading-actions"><slot name="actions" /></div>
  </header>
</template>

<style scoped>
.page-heading { display: flex; flex-wrap: wrap; align-items: end; justify-content: space-between; gap: .65rem 1rem; padding: .25rem 0 .8rem; min-width: 0; }
.folio { margin: 0 0 .45rem; color: var(--text-brand); font: 650 .69rem/1.45 var(--font-mono); letter-spacing: .15em; }
.title { margin: 0; color: var(--text-heading); font: 760 clamp(1.52rem, 3vw, 2.2rem)/1.25 var(--font-display); letter-spacing: -.025em; }
.lead { margin: .45rem 0 0; color: var(--text-muted); font-size: .88rem; line-height: 1.65; }
.heading-actions { display: flex; align-items: center; flex-wrap: wrap; gap: .5rem; }
</style>
