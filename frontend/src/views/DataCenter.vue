<template>
  <div class="glass-panel">
    <h2>数据接入中心</h2>

    <el-upload
      ref="uploadRef"
      drag
      :auto-upload="false"
      :on-change="onFileChange"
      :limit="1"
      accept=".xlsx,.xls,.csv,.geojson,.json,.tif,.tiff"
    >
      <div>拖入文件或点击选择（面板 / 边界 / 栅格）</div>
    </el-upload>

    <p v-if="detectError" style="color: var(--holo-accent)">{{ detectError }}</p>
    <el-button v-if="detectError && !preview" size="small" @click="reset">清除重试</el-button>

    <template v-if="preview">
      <h3>识别结果：{{ typeLabel }}<template v-if="preview.year_hint">（{{ preview.year_hint }} 年）</template></h3>

      <el-table v-if="preview.mapping" :data="sampleRows" size="small" max-height="280">
        <el-table-column v-for="(name, key) in mappingLabels" :key="key" :prop="key" :label="name" />
      </el-table>

      <p v-for="(issue, i) in preview.issues?.slice(0, 5)" :key="i" style="color: var(--holo-accent); font-size: 12px">
        第 {{ issue.row + 1 }} 行：{{ issue.message }}
      </p>

      <el-input-number v-if="preview.type === 'raster'" v-model="classCode" :min="1" :max="30" />
      <el-switch v-if="preview.type === 'boundary'" v-model="gcj02" active-text="GCJ-02 坐标" />

      <div v-if="!preview.error" style="margin-top: 12px; display: flex; gap: 8px">
        <el-button type="primary" @click="confirmImport">确认入库</el-button>
        <el-button @click="reset">重新选择</el-button>
      </div>
    </template>

    <h3 v-if="versions.length">数据版本</h3>
    <el-table :data="versions" size="small" v-if="versions.length">
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column label="类型" width="90">
        <template #default="{ row }">{{ typeLabels[row.kind] ?? row.kind }}</template>
      </el-table-column>
      <el-table-column prop="label" label="标签" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">{{ statusLabels[row.status] ?? row.status }}</template>
      </el-table-column>
      <el-table-column label="操作" width="140">
        <template #default="{ row }">
          <el-button v-if="row.status !== 'active'" size="small" @click="activate(row.id)">激活</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'

interface Preview {
  type: string
  error?: string | null
  mapping?: Record<string, number>
  sample_rows?: Array<Record<string, unknown>>
  issues?: Array<{ row: number; message: string }>
  year_hint?: number | null
  unique_values?: number[]
  counts?: Record<string, number>
}

interface DataVersion {
  id: number
  kind: string
  label: string
  status: string
  created_at: string
  activated_at: string | null
}

interface UploadResponse {
  upload_id: string
  filename: string
  type: string
  preview: Preview | null
}

const typeLabels: Record<string, string> = { panel: '统计面板', boundary: '行政边界', raster: '分类栅格' }
const statusLabels: Record<string, string> = { active: '当前', superseded: '已被取代' }

const preview = ref<Preview | null>(null)
const detectError = ref('')
const versions = ref<DataVersion[]>([])
const classCode = ref(8)
const gcj02 = ref(false)
const uploadId = ref('')
const uploadRef = ref<{ clearFiles?: () => void } | null>(null)

const typeLabel = computed(() => typeLabels[preview.value?.type ?? ''] ?? preview.value?.type ?? '')

const mappingLabels = computed(() => {
  const m = preview.value?.mapping ?? {}
  const labels: Record<string, string> = {}
  for (const [key, col] of Object.entries(m)) {
    labels[key] = `${key}（列${col + 1}）`
  }
  return labels
})

const sampleRows = computed(() => preview.value?.sample_rows ?? [])

async function onFileChange(uploadFile: { raw?: File }) {
  if (!uploadFile.raw) return
  detectError.value = ''
  preview.value = null
  const form = new FormData()
  form.append('file', uploadFile.raw)
  try {
    const { data } = await axios.post<UploadResponse>('/api/v1/ingest/upload', form)
    uploadId.value = data.upload_id
    if (!data.preview || data.type === 'unknown') {
      detectError.value = '无法识别文件类型，请上传面板/边界/栅格文件'
      return
    }
    if (data.preview.error) {
      detectError.value = data.preview.error
      return
    }
    preview.value = data.preview
  } catch (e) {
    detectError.value = '上传失败：' + String(e)
  }
}

async function confirmImport() {
  try {
    const { data } = await axios.post('/api/v1/ingest/confirm', {
      upload_id: uploadId.value,
      quality: 'S',
      class_code: classCode.value,
      gcj02: gcj02.value,
    })
    alert(`入库完成：${JSON.stringify(data.audit ?? data)}`)
    reset()
    loadVersions()
  } catch (e) {
    alert('入库失败：' + String(e))
  }
}

async function activate(id: number) {
  try {
    await axios.post(`/api/v1/ingest/versions/${id}/activate`)
    loadVersions()
  } catch (e) {
    alert('激活失败：' + String(e))
  }
}

async function loadVersions() {
  try {
    const { data } = await axios.get<DataVersion[]>('/api/v1/ingest/versions')
    versions.value = data
  } catch (e) {
    detectError.value = '版本列表加载失败：' + String(e)
  }
}

function reset() {
  preview.value = null
  uploadId.value = ''
  detectError.value = ''
  uploadRef.value?.clearFiles?.()
}

onMounted(loadVersions)
</script>
