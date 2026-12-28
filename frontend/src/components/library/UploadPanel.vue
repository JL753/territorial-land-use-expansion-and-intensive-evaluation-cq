<script setup lang="ts">
import { computed, onScopeDispose, ref, shallowRef } from 'vue'
import { ApiError, errorMessage, requestJson } from '../../api/http'
import { libraryApi, type BatchTicket, type BoundaryItem, type Declaration, type ImportManifest } from '../../api/library'
import { archiveFile, type UploadStatus } from '../../api/uploadFile'
import { useCatalogHeadStore } from '../../stores/catalogHead'
import { useToastStore } from '../../stores/toasts'
import ImportDeclarations from './ImportDeclarations.vue'
import { buildDeclaration, draftFor, type Draft } from './importDraft'

const props = defineProps<{ editions: BoundaryItem[] }>()
const emit = defineEmits<{ queued: [ticket: BatchTicket] }>()
const catalog = useCatalogHeadStore()
const toasts = useToastStore()
const drafts = ref<Draft[]>([])
const resumeId = ref('')
const defaultBoundary = ref('')
const upload = shallowRef<{ name: string; id: string; completed: number; total: number }>()
const active = shallowRef<AbortController>()
const submitting = ref(false)
const problem = ref('')
const noted = ref('')
const reapply = shallowRef<{ revision: number; declarations: string }>()
let previousKey = ''
let requestId = ''
const pageLifetime = new AbortController()
onScopeDispose(() => { active.value?.abort(); pageLifetime.abort() })

const declarations = computed<Record<string, Declaration> | null>(() => {
  const ready = new Map<string, Declaration>()
  for (const draft of drafts.value) {
    const definition = buildDeclaration(draft, drafts.value)
    if (definition) ready.set(draft.upload.upload_id, definition)
  }
  // A panel and the new boundary it depends on must be submitted together.
  const independent = Array.from(ready).filter(([, definition]) =>
    !definition.boundary_upload_id || ready.get(definition.boundary_upload_id)?.kind === 'boundary')
  return independent.length ? Object.fromEntries(independent) : null
})
const readyCount = computed(() => Object.keys(declarations.value ?? {}).length)
const confirmation = computed(() => reapply.value?.declarations === JSON.stringify(declarations.value) ? reapply.value : undefined)

async function stage(status: UploadStatus, signal: AbortSignal) {
  if (!status.asset_sha256 || status.status !== 'complete') throw new ApiError(409, 'upload_not_complete', '该上传尚未完成，请选回原件续传。')
  const inspection = await libraryApi.inspect(status.upload_id, signal)
  if (signal.aborted) return
  if (!drafts.value.some((entry) => entry.upload.upload_id === status.upload_id)) {
    drafts.value.push(draftFor(status, inspection, defaultBoundary.value))
  }
}

async function addFiles(event: Event) {
  const input = event.currentTarget as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  if (!files.length || active.value || submitting.value) return
  if (files.length + drafts.value.length > 64 || (resumeId.value.trim() && files.length !== 1)) {
    problem.value = '每批最多 64 个原件；续传时一次只能选择一个原件。'
    return
  }
  const controller = new AbortController()
  active.value = controller
  problem.value = ''
  noted.value = ''
  reapply.value = undefined
  try {
    for (const file of files) {
      const status = await archiveFile(file, {
        resumeId: resumeId.value.trim() || undefined, signal: controller.signal,
        onProgress: (progress, completed, total) => {
          upload.value = { name: file.name, id: progress.upload_id, completed, total }
        },
      })
      await stage(status, controller.signal)
      resumeId.value = ''
    }
    if (declarations.value && !controller.signal.aborted) await enqueue()
    else if (!controller.signal.aborted) {
      noted.value = '原件已归档。补齐有来源的声明后即可入库，不替换任何原件。'
      toasts.notify('原件已归档，等待补齐声明。', 'success')
    }
  } catch (error) {
    problem.value = controller.signal.aborted ? '已停止传输。可用以下续传编号选回同一原件。' : errorMessage(error)
    if (upload.value?.id && !drafts.value.some((item) => item.upload.upload_id === upload.value?.id)) resumeId.value = upload.value.id
  } finally {
    active.value = undefined
  }
}

async function restoreArchive(id = resumeId.value.trim()) {
  if (!id || active.value || submitting.value || drafts.value.length >= 64) return
  resumeId.value = id
  problem.value = ''
  const controller = new AbortController()
  active.value = controller
  try {
    const status = await requestJson<UploadStatus>(`/library/uploads/${encodeURIComponent(id)}`, { signal: controller.signal })
    await stage(status, controller.signal)
    resumeId.value = ''
    noted.value = '已打开归档原件，可修正声明后重新入库。'
  } catch (error) {
    if (!controller.signal.aborted) problem.value = errorMessage(error)
  } finally {
    active.value = undefined
  }
}

async function enqueue(applyHistorical = false) {
  const selected = declarations.value
  if (submitting.value || !selected || pageLifetime.signal.aborted) return
  const confirmed = confirmation.value
  if (applyHistorical !== Boolean(confirmed)) return
  const expected = confirmed?.revision ?? catalog.head?.revision
  const data = { upload_ids: Object.keys(selected), declarations: selected,
    ...(applyHistorical ? { reapply: true } : {}), ...(expected != null ? { expected_revision: expected } : {}),
  }
  const key = JSON.stringify(data)
  if (key !== previousKey) { previousKey = key; requestId = crypto.randomUUID() }
  const manifest: ImportManifest = { ...data, request_id: requestId }
  submitting.value = true
  problem.value = ''
  try {
    const ticket = await libraryApi.queue(manifest, pageLifetime.signal)
    if (pageLifetime.signal.aborted) return
    removeSubmitted(data.upload_ids)
    const left = drafts.value.length ? `另有 ${drafts.value.length} 份原件已归档，等待补充声明。` : ''
    noted.value = `已受理批次 #${ticket.batch_id}；只有校验通过的条目会并入资料库。${left}`
    toasts.notify(`已受理批次 #${ticket.batch_id}，校验结果见任务进度。`, 'success')
    reapply.value = undefined
    emit('queued', ticket)
  } catch (error) {
    if (pageLifetime.signal.aborted) return
    problem.value = errorMessage(error)
    if (error instanceof ApiError && error.code === 'reapply_required' && typeof error.fields.current_revision === 'number') {
      reapply.value = { revision: error.fields.current_revision, declarations: JSON.stringify(selected) }
    } else if (error instanceof ApiError && error.code === 'stale_catalog') {
      reapply.value = undefined
      void catalog.refresh()
    }
  } finally {
    submitting.value = false
  }
}

function removeSubmitted(ids: string[]) {
  const submitted = new Set(ids)
  drafts.value = drafts.value.filter((draft) => !submitted.has(draft.upload.upload_id))
  // A remaining staging draft must select the actual published edition (if it
  // passes validation), not reference an upload id in a different batch.
  for (const draft of drafts.value) if (submitted.has(draft.boundary)) draft.boundary = ''
  upload.value = undefined
}

function resetDrafts() {
  drafts.value = []; upload.value = undefined; noted.value = ''; problem.value = ''; reapply.value = undefined
  previousKey = ''; requestId = ''
}

defineExpose({ restoreArchive })
</script>

<template>
  <section aria-labelledby="upload-title">
    <h2 id="upload-title">归档与增量合并</h2>
    <p class="muted">选择文件后立即上传至当前资料库并执行原件预检。核对识别结果与声明后再提交合并，同口径不同值的记录留待人工核对。</p>
    <div class="library-fields">
      <label>已核对的默认统计区划版<select v-model="defaultBoundary" :disabled="!!active || submitting">
        <option value="">上传后逐个选择</option>
        <option v-for="edition in props.editions" :key="edition.edition_id" :value="String(edition.edition_id)">{{ edition.label }} · #{{ edition.edition_id }}</option>
      </select></label>
      <label>续传 / 已归档上传编号<input v-model="resumeId" maxlength="36" autocomplete="off" :disabled="!!active || submitting" placeholder="普通上传可留空"></label>
    </div>
    <div class="upload-area">
      <label for="library-files">选择统计表、边界、分类栅格（可多选）</label>
      <input id="library-files" type="file" multiple accept=".csv,.xls,.xlsx,.geojson,.json,.zip,.tif,.tiff" :disabled="!!active || submitting" @change="addFiles">
      <button type="button" :disabled="!resumeId.trim() || !!active || submitting" @click="restoreArchive()">打开已归档原件</button>
      <button v-if="active && !submitting" type="button" @click="active?.abort()">停止本次传输</button>
      <p v-if="upload" class="muted" role="status">{{ upload.name }}：{{ upload.completed }}/{{ upload.total }} 块；续传编号 <code>{{ upload.id }}</code></p>
    </div>
    <ImportDeclarations v-for="draft in drafts" :key="draft.upload.upload_id" :draft="draft" :peers="drafts" :editions="props.editions" :disabled="!!active || submitting" />
    <div v-if="drafts.length" class="library-actions">
      <button :disabled="!readyCount || !!active || submitting || !!confirmation" type="button" class="primary" @click="enqueue()">按声明提交合并<span v-if="readyCount">（{{ readyCount }} 份）</span></button>
      <button v-if="confirmation" :disabled="!!active || submitting" type="button" @click="enqueue(true)">在修订 {{ confirmation.revision }} 重新采用</button>
      <button :disabled="!!active || submitting" type="button" @click="resetDrafts">清空本页草稿（保留原件）</button>
      <span v-if="readyCount < drafts.length" class="muted">{{ drafts.length - readyCount }} 份待补充分批声明或区划。声明齐备的原件可先提交。</span>
    </div>
    <p v-if="problem" role="alert" class="library-warning">{{ problem }}</p>
    <p v-if="noted" role="status">{{ noted }}</p>
  </section>
</template>
