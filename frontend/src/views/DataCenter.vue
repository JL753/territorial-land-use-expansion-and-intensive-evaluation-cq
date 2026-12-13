<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter, type LocationQueryRaw } from 'vue-router'
import type { BatchTicket } from '../api/library'
import CatalogTable from '../components/library/CatalogTable.vue'
import ConflictsPanel from '../components/library/ConflictsPanel.vue'
import ImportHistory from '../components/library/ImportHistory.vue'
import ImportSteps from '../components/library/ImportSteps.vue'
import PageHeading from '../components/ui/PageHeading.vue'
import JobProgress from '../components/library/JobProgress.vue'
import UploadPanel from '../components/library/UploadPanel.vue'
import VersionsPanel from '../components/library/VersionsPanel.vue'
import FirstRunGuide from '../components/library/FirstRunGuide.vue'
import DataSources from '../components/library/DataSources.vue'
import { useBoundaryOptions } from '../components/library/useBoundaryOptions'
import { useCatalogHeadStore } from '../stores/catalogHead'
import '../styles/library.css'

const catalog = useCatalogHeadStore()
const route = useRoute()
const router = useRouter()
const sections = [
  { id: 'imports', name: '导入与任务' }, { id: 'catalog', name: '资料目录' },
  { id: 'conflicts', name: '冲突核对' }, { id: 'versions', name: '快照管理' }, { id: 'sources', name: '数据源' },
] as const
type Section = (typeof sections)[number]['id']
const props = defineProps<{ initialSection?: string }>()
function validSection(value: unknown): Section { return sections.find((item) => item.id === value)?.id ?? 'imports' }
const requestedSnapshot = computed(() => {
  const value = route.query.snapshot_id
  if (typeof value !== 'string' || !/^[1-9]\d*$/.test(value)) return null
  const id = Number(value)
  return Number.isSafeInteger(id) ? id : null
})
const section = ref<Section>(requestedSnapshot.value ? 'catalog' : validSection(route.query.section ?? props.initialSection))
watch(() => [route.query.section, route.query.snapshot_id] as const, ([value]) => {
  inspectedSnapshot.value = requestedSnapshot.value
  section.value = requestedSnapshot.value ? 'catalog' : validSection(value ?? props.initialSection)
}, { flush: 'sync' })
const uploads = ref<InstanceType<typeof UploadPanel>>()
const activeBatch = ref<number | null>(null)
const inspectedSnapshot = ref<number | null>(requestedSnapshot.value)
const epoch = ref(0)
const workingSnapshot = computed(() => catalog.head?.snapshot_id ?? null)
const catalogSnapshot = computed(() => inspectedSnapshot.value ?? workingSnapshot.value)
const { editions, busy: editionsBusy, problem: editionsProblem, refresh: refreshEditions } = useBoundaryOptions(() => workingSnapshot.value)

onMounted(() => { if (!catalog.head) void catalog.refresh() })

function queued(ticket: BatchTicket) {
  activeBatch.value = ticket.batch_id
  epoch.value++
}

function changed() {
  epoch.value++
  void catalog.refresh()
}

function selectSection(value: Section, snapshot = value === 'catalog' ? inspectedSnapshot.value : null) {
  section.value = value
  inspectedSnapshot.value = snapshot
  const query: LocationQueryRaw = { ...route.query }
  delete query.section
  delete query.snapshot_id
  if (value !== 'imports') query.section = value
  if (value === 'catalog' && snapshot !== null) query.snapshot_id = String(snapshot)
  void router.replace({ query })
}

function viewSnapshot(id: number) { selectSection('catalog', id) }

async function focusUpload() {
  await nextTick()
  const input = document.getElementById('library-files') as HTMLInputElement | null
  input?.scrollIntoView?.({ behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'center' })
  input?.focus()
}

function reopen(id: string) {
  void uploads.value?.restoreArchive(id)
}
</script>

<template>
  <div class="library-workspace">
    <PageHeading kicker="ARCHIVE & LINEAGE / 03" title="数据中心" description="归档原件、追加可用事实并复核来源。新资料不会覆盖历史原件和成果。">
      <template #actions>
        <div class="library-head-state">
          <strong v-if="catalog.head">快照 #{{ catalog.head.snapshot_id }} · 修订 {{ catalog.head.revision }}</strong>
          <span v-else-if="!catalog.problem" role="status">正在读取当前目录…</span>
          <template v-else><span role="alert" class="library-warning">{{ catalog.problem }}</span><button type="button" @click="changed">重新读取快照</button></template>
        </div>
      </template>
    </PageHeading>
    <nav aria-label="资料库功能" class="library-tabs">
      <button v-for="(item, index) in sections" :key="item.id" type="button" :aria-pressed="section === item.id" @click="selectSection(item.id)">
        <span aria-hidden="true">0{{ index + 1 }}</span> {{ item.name }}
      </button>
    </nav>

    <FirstRunGuide v-if="section === 'imports' && catalog.head?.revision === 0" @start="focusUpload" />
    <p class="library-section-note">{{ section === 'imports' ? '保留原件与真实批次进度' : section === 'catalog' ? '按资料类型与年份核查已选值及来源' : section === 'conflicts' ? '比较竞值并人工核对' : section === 'versions' ? '查看、比对与切换资料版本' : '外部数据平台入口与下载前核验' }}</p>
    <div v-show="section === 'imports'" class="library-panel library-imports">
      <ImportSteps />
      <div class="library-inputs">
        <p v-if="editionsBusy" role="status" class="muted">正在读取当前区划版本…</p>
        <p v-if="editionsProblem" class="library-warning" role="alert">{{ editionsProblem }} <button type="button" @click="refreshEditions">重试区划清单</button></p>
        <UploadPanel ref="uploads" :editions="editions" @queued="queued" />
      </div>
      <JobProgress v-if="activeBatch !== null" :key="activeBatch" :batch-id="activeBatch" @settled="changed" />
      <ImportHistory :epoch="epoch" :active-batch="activeBatch" @select="activeBatch = $event" @reopen="reopen" @view-snapshot="viewSnapshot" />
    </div>
    <div v-if="section === 'catalog'" class="library-panel">
      <div v-if="inspectedSnapshot !== null" class="library-actions library-history-view">
        <span class="library-tag">查看固定快照 #{{ inspectedSnapshot }}，未切换工作区</span>
        <button type="button" @click="selectSection('catalog', null)">回到当前快照</button>
      </div>
      <CatalogTable :snapshot-id="catalogSnapshot" :epoch="epoch" />
    </div>
    <div v-if="section === 'conflicts'" class="library-panel">
      <ConflictsPanel :epoch="epoch" @changed="changed" />
    </div>
    <div v-if="section === 'versions'" class="library-panel">
      <VersionsPanel :epoch="epoch" @changed="changed" @view="viewSnapshot" />
    </div>
    <div v-if="section === 'sources'" class="library-panel"><DataSources /></div>
  </div>
</template>
