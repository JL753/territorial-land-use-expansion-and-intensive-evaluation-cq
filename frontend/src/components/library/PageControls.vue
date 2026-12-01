<script setup lang="ts">
defineProps<{ page: number; count: number; next: number | null; busy?: boolean }>()
const emit = defineEmits<{ 'update:page': [next: number] }>()
</script>
<template>
  <div class="library-actions" aria-label="分页">
    <button type="button" :disabled="page <= 1 || busy" @click="emit('update:page', page - 1)">上一页</button>
    <span>第 {{ page }} 页 · {{ count }} 项</span>
    <button type="button" :disabled="next === null || busy" @click="next !== null && emit('update:page', next)">下一页</button>
  </div>
</template>
