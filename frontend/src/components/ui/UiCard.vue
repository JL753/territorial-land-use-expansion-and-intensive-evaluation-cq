<template>
  <section class="ui-card"><slot /></section>
</template>

<style scoped>
.ui-card { min-width: 0; padding: var(--space-md); border: 1px solid var(--line); border-radius: var(--radius-lg); box-shadow: var(--shadow-card); background: var(--surface-card); }
</style>
