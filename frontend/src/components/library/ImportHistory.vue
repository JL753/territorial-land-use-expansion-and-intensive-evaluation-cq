<script setup lang="ts">
import { libraryApi, type Batch } from '../../api/library'
import PageControls from './PageControls.vue'
import { useLibraryPage } from './useLibraryPage'

const props = defineProps<{ epoch: number; activeBatch: number | null }>()
const emit = defineEmits<{ select: [id: number]; reopen: [id: string]; viewSnapshot: [id: number] }>()
const { data, busy, problem, page, refresh } = useLibraryPage((page, signal) => {
  void props.epoch
  return libraryApi.imports(page, signal)
})
const labels: Record<Batch['status'], string> = {
  queued: '排队', running: '执行中', succeeded: '处理完成', failed: '失败', rejected: '已拒绝',
}
</script>

<template>
  <section aria-labelledby="import-history-title">
    <div class="library-actions library-heading">
      <h2 id="import-history-title">导入历史</h2>
      <button type="button" :disabled="busy" @click="refresh">刷新批次</button>
    </div>
    <p class="muted">只记录真实批次。处理完成不等于所有条目已发布；待核对与解析失败详情见批次。</p>
    <p v-if="busy" role="status">正在读取导入批次…</p>
    <p v-else-if="problem" class="library-warning" role="alert">{{ problem }}</p>
    <p v-else-if="!data?.results.length" class="muted">还没有提交过导入。</p>
    <template v-else>
      <div class="library-table">
        <table>
          <caption class="sr-only">按提交时间倒序的资料批次</caption>
          <thead><tr><th scope="col">批次与时间</th><th scope="col">处理状态</th><th scope="col">结果快照</th><th scope="col">归档入口</th></tr></thead>
          <tbody><tr v-for="item in data.results" :key="item.batch_id">
            <th scope="row"><button type="button" :aria-pressed="activeBatch === item.batch_id" @click="emit('select', item.batch_id)">查看批次 #{{ item.batch_id }}</button><br><small>{{ new Date(item.created_at).toLocaleString() }}</small></th>
            <td><span class="library-tag">{{ labels[item.status] }}</span><span v-if="item.summary.conflicts"> · {{ item.summary.conflicts }} 项竞值</span></td>
            <td><button v-if="item.result_snapshot_id !== null" type="button" @click="emit('viewSnapshot', item.result_snapshot_id)">查看快照 #{{ item.result_snapshot_id }}</button><span v-else class="muted">—</span></td>
            <td>
              <details v-if="item.can_reopen && item.upload_ids.length">
                <summary>打开本批原件</summary>
                <ul><li v-for="id in item.upload_ids" :key="id"><button type="button" @click="emit('reopen', id)"><span class="sr-only">打开归档 </span><code>{{ id }}</code></button></li></ul>
              </details>
              <span v-else class="muted">仅上传者可修订声明</span>
            </td>
          </tr></tbody>
        </table>
      </div>
      <PageControls v-model:page="page" :count="data.count" :next="data.next" />
    </template>
  </section>
</template>
