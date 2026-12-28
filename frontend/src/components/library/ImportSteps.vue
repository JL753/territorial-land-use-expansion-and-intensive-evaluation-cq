<script setup lang="ts">
const steps = ['上传与预检', '声明口径', '预览质检', '冲突核对', '发布快照']
</script>

<template>
  <section aria-labelledby="import-steps-title">
    <h2 id="import-steps-title">资料入库流程</h2>
    <ol class="import-steps" aria-label="资料入库流程">
      <li v-for="(step, index) in steps" :key="step"><span aria-hidden="true">0{{ index + 1 }}</span><strong>{{ step }}</strong></li>
    </ol>
    <p class="muted">选择原件后自动上传并预检。请先核对文件类型和声明，完整校验由后台批次执行。无冲突的可用资料可直接发布，竞值留待人工核对。实际进度以下方批次为准。</p>
  </section>
</template>

<style scoped>
#import-steps-title { font-size: 1rem; }
.import-steps { list-style: none; padding: 0; margin: .65rem 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 8rem), 1fr)); gap: .45rem; }
.import-steps li { display: flex; flex-wrap: wrap; align-items: center; gap: .35rem; padding: .55rem .65rem; border-radius: var(--radius-sm); background: var(--surface-inset); }
.import-steps span { font: .75rem var(--font-mono); color: var(--text-brand); }
.import-steps strong { font-size: .85rem; color: var(--text-heading); }
.muted { margin: .55rem 0 0; font-size: .85rem; }
</style>
