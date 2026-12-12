<script setup lang="ts">
import { ref, useId, watchEffect } from 'vue'
import UiButton from './UiButton.vue'

defineProps<{ title: string; locked?: boolean; placement?: 'end' }>()
const open = defineModel<boolean>({ required: true })
const element = ref<HTMLDialogElement>()
const titleId = useId()
watchEffect(() => {
  const dialog = element.value
  if (!dialog || dialog.open === open.value) return
  if (open.value) dialog.showModal()
  else dialog.close()
}, { flush: 'post' })
</script>

<template>
  <dialog ref="element" class="ui-dialog" :data-placement="placement" :aria-labelledby="titleId" @close="open = false" @cancel.prevent="!locked && (open = false)">
    <header class="dialog-header">
      <h2 :id="titleId">{{ title }}</h2>
      <UiButton autofocus :disabled="locked" @click="open = false">关闭</UiButton>
    </header>
    <slot />
  </dialog>
</template>

<style scoped>
.ui-dialog { width: min(36rem, calc(100% - 1.5rem)); max-height: min(84dvh, 44rem); color: var(--text-body); background: var(--surface-card); padding: clamp(.85rem, 3vw, 1.5rem); border: 1px solid var(--line); border-radius: var(--radius-lg); box-shadow: var(--shadow-popover); overflow: auto; overflow-wrap: anywhere; }
.ui-dialog[data-placement='end'] { position: fixed; inset-block: 0; inset-inline: auto 0; margin: 0; box-sizing: border-box; width: min(26rem, 100%); height: 100dvh; max-height: 100dvh; border-radius: var(--radius-lg) 0 0 var(--radius-lg); }
.ui-dialog::backdrop { background: rgb(8 24 34 / 61%); }
.dialog-header { display: flex; align-items: start; justify-content: space-between; gap: .7rem; }
.dialog-header h2 { color: var(--text-heading); font-size: 1.25rem; margin: .25rem 0 .55rem; }
</style>
