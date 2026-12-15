<script setup lang="ts">
import { onScopeDispose, shallowRef, ref } from 'vue'
import { ApiError, errorMessage } from '../../api/http'
import { libraryApi, type VersionDiff } from '../../api/library'
import { useLibraryPage } from './useLibraryPage'
import PageControls from './PageControls.vue'

const props = defineProps<{ epoch: number }>()
const emit = defineEmits<{ changed: []; view: [id: number] }>()
const { data, page, busy, problem, refresh } = useLibraryPage((page, signal) => {
  void props.epoch
  return libraryApi.versions(page, signal)
})
const pending = ref(false)
const notice = ref('')
const problemInAction = ref(false)
const preview = shallowRef<{ target: number; from: number; revision: number; rollback: boolean; delta: VersionDiff }>()
const lifetime = new AbortController()
onScopeDispose(() => lifetime.abort())

async function compare(target: number, rollback = false) {
  if (!data.value || pending.value) return
  const { revision, snapshot_id: from } = data.value
  pending.value = true; notice.value = ''; problemInAction.value = false; preview.value = undefined
  try {
    const delta = await libraryApi.compare(target, from, lifetime.signal)
    preview.value = { target, from, revision, rollback, delta }
  } catch (error) {
    if (!lifetime.signal.aborted) { problemInAction.value = true; notice.value = errorMessage(error) }
  } finally { pending.value = false }
}

async function change() {
  if (!preview.value || pending.value) return
  const { target, revision, rollback } = preview.value
  pending.value = true; notice.value = ''; problemInAction.value = false
  try {
    const result = rollback ? await libraryApi.rollback(revision, lifetime.signal)
      : await libraryApi.activate(target, revision, lifetime.signal)
    notice.value = `当前工作区：快照 #${result.snapshot_id}（修订 ${result.revision}）。原件和旧运行均保留。`
    preview.value = undefined
    emit('changed')
    refresh()
  } catch (error) {
    if (lifetime.signal.aborted) return
    problemInAction.value = true; notice.value = errorMessage(error)
    if (error instanceof ApiError && error.status === 409) {
      notice.value += ' 请从更新后的版本清单重新预览。'
      preview.value = undefined; emit('changed'); refresh()
    }
  } finally { pending.value = false }
}
</script>

<template>
  <section aria-labelledby="versions-title">
    <h2 id="versions-title">快照与回滚</h2>
    <p class="muted">切换只改变工作视图，面板、边界、分类栅格与 DEM 一起切换；固定输入的旧运行不变。</p>
    <p v-if="notice" :role="problemInAction ? 'alert' : 'status'" :class="{ 'library-warning': problemInAction }">{{ notice }}</p>
    <p v-if="busy" role="status">正在读取版本…</p>
    <p v-else-if="problem" role="alert" class="library-warning">{{ problem }} <button @click="refresh">重试</button></p>
    <template v-else-if="data">
      <div class="library-actions"><span class="library-tag">当前 #{{ data.snapshot_id }} · 修订 {{ data.revision }}</span>
        <button v-if="data.rollback_target_id !== null" type="button" :disabled="pending" @click="compare(data.rollback_target_id, true)">预览回滚到 #{{ data.rollback_target_id }}</button>
        <span v-else class="muted">没有可回滚的活动转换。</span>
      </div>
      <article v-if="preview" class="asset-card" aria-live="polite">
        <h3>{{ preview.rollback ? '回滚' : '切换' }}预览：#{{ preview.from }} → #{{ preview.target }}</h3>
        <ul>
          <li>面板：新增 {{ preview.delta.panel.added.length }}；移出工作视图 {{ preview.delta.panel.removed.length }}；值修订 {{ preview.delta.panel.revised.length }}；仅来源变化 {{ preview.delta.panel.sources_changed.length }}。</li>
          <li>边界：+{{ preview.delta.boundaries.added.length }} / −{{ preview.delta.boundaries.removed.length }}；分类栅格：+{{ preview.delta.rasters.added.length }} / −{{ preview.delta.rasters.removed.length }}；DEM：+{{ preview.delta.terrain.added.length }} / −{{ preview.delta.terrain.removed.length }}。</li>
        </ul>
        <details><summary>面板差异摘要</summary><ul>
          <li v-for="row in [...preview.delta.panel.added, ...preview.delta.panel.revised, ...preview.delta.panel.sources_changed, ...preview.delta.panel.removed].slice(0, 30)" :key="row.key_digest">
            {{ row.region_code }} / {{ row.year }} / {{ row.indicator_key }}：{{ row.previous ? `${row.previous.value} → ` : '' }}{{ row.value }} {{ row.unit }} · {{ row.evidence_ids.length }} 条来源
          </li>
        </ul><p class="muted">最多展示前 30 条细目，以上数量为完整比对结果。</p></details>
        <div class="library-actions"><button type="button" class="primary" :disabled="pending" @click="change">确认{{ preview.rollback ? '回滚' : '切换' }}到 #{{ preview.target }}</button>
          <button type="button" :disabled="pending" @click="preview = undefined">取消</button></div>
      </article>
      <div class="library-table"><table>
        <caption class="sr-only">不可变资料快照</caption>
        <thead><tr><th scope="col">快照</th><th scope="col">创建记录</th><th scope="col">最近激活</th><th scope="col">操作</th></tr></thead>
        <tbody><tr v-for="item in data.results" :key="item.snapshot_id">
          <th scope="row">#{{ item.snapshot_id }}</th>
          <td>{{ item.summary || '初始空快照' }}<br><small>{{ item.actor ?? '系统' }} · {{ new Date(item.created_at).toLocaleString() }} · r{{ item.revision }}</small></td>
          <td>r{{ item.last_activated_revision }}</td>
          <td><div class="library-actions"><button type="button" @click="emit('view', item.snapshot_id)">查看目录</button><span v-if="item.snapshot_id === data.snapshot_id" class="library-tag">当前</span><button v-else type="button" :disabled="pending" @click="compare(item.snapshot_id)">比较并切换</button></div></td>
        </tr></tbody>
      </table></div>
      <PageControls v-model:page="page" :count="data.count" :next="data.next" />
    </template>
  </section>
</template>
