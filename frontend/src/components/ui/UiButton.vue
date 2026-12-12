<script setup lang="ts">
withDefaults(defineProps<{
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  type?: 'button' | 'submit' | 'reset'
  disabled?: boolean
  loading?: boolean
}>(), { variant: 'secondary', type: 'button' })
</script>

<template>
  <button class="ui-button" :data-variant="variant" :type="type" :aria-busy="loading || undefined" :disabled="disabled || loading">
    <slot />
  </button>
</template>

<style scoped>
.ui-button { display: inline-flex; align-items: center; justify-content: center; gap: .4rem; min-height: 2.15rem; padding: .4rem .7rem; border: 1px solid var(--line-strong); border-radius: var(--radius-sm); font: inherit; font-weight: 650; background: var(--surface-card); color: var(--text-body); cursor: pointer; transition: background var(--motion-fast), border-color var(--motion-fast); }
.ui-button:not(:disabled):hover { background: var(--surface-selected); border-color: var(--brand-500); }
.ui-button[data-variant='ghost'] { border-color: transparent; background: transparent; }
.ui-button[data-variant='primary'] { background: var(--brand-500); border-color: var(--brand-500); color: var(--text-on-brand); }
.ui-button[data-variant='primary']:not(:disabled):hover { background: color-mix(in srgb, var(--brand-500) 89%, var(--text-heading)); }
.ui-button[data-variant='danger'] { background: var(--danger-surface); color: var(--danger); border-color: var(--danger); }
.ui-button:disabled { cursor: not-allowed; opacity: .62; }
</style>
