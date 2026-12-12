<script setup lang="ts">
import { useToastStore } from '../../stores/toasts'
import UiButton from './UiButton.vue'
const toasts = useToastStore()
</script>

<template>
  <div v-if="toasts.notice" class="workspace-notice" :data-tone="toasts.notice.tone" data-workspace-notice>
    <p role="status">{{ toasts.notice.text }}</p>
    <UiButton variant="ghost" aria-label="关闭通知" @click="toasts.dismiss">关闭</UiButton>
  </div>
</template>

<style scoped>
.workspace-notice { display: flex; align-items: center; justify-content: space-between; gap: .7rem; background: var(--surface-selected); border: 1px solid var(--line); border-radius: var(--radius-md); padding: .35rem .6rem .35rem .85rem; margin-bottom: var(--space-sm); color: var(--text-body); }
.workspace-notice p { margin: 0; font-size: .87rem; overflow-wrap: anywhere; }
.workspace-notice[data-tone='success'] { background: var(--positive-surface); color: var(--positive); }
.workspace-notice[data-tone='warning'] { background: var(--warning-surface); color: var(--warning); }
</style>
