import { ApiError, requestJson, requestRaw, jsonPost } from './http'

export interface UploadPart { index: number; sha256: string }
export interface UploadStatus {
  upload_id: string
  filename: string
  byte_size: number
  part_size: number
  status: 'open' | 'complete' | 'rejected'
  received: UploadPart[]
  asset_sha256: string | null
}

interface UploadOptions {
  resumeId?: string
  signal?: AbortSignal
  onProgress?: (status: UploadStatus, completed: number, total: number) => void
}

const shaPattern = /^[a-f0-9]{64}$/

export async function chunkDigest(blob: Blob): Promise<string> {
  if (!globalThis.crypto?.subtle) throw new ApiError(0, 'secure_context_required', '分片校验需要 HTTPS 或本机地址。')
  const digest = await crypto.subtle.digest('SHA-256', await blob.arrayBuffer())
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('')
}

function partSlice(file: File, size: number, index: number): Blob {
  const start = size * index
  return file.slice(start, Math.min(start + size, file.size), 'application/octet-stream')
}

async function verifyResume(file: File, status: UploadStatus, total: number, signal?: AbortSignal) {
  const received = new Set<number>()
  for (const part of status.received) {
    signal?.throwIfAborted()
    if (!Number.isSafeInteger(part.index) || part.index < 0 || part.index >= total || received.has(part.index) || !shaPattern.test(part.sha256)) {
      throw new ApiError(0, 'invalid_upload_status', '服务返回了无效的续传分片信息。')
    }
    if (await chunkDigest(partSlice(file, status.part_size, part.index)) !== part.sha256) {
      throw new ApiError(409, 'resume_content_mismatch', '所选文件的内容与已保留分片不一致，不会继续传输。')
    }
    received.add(part.index)
  }
  return received
}

export async function archiveFile(file: File, options: UploadOptions = {}): Promise<UploadStatus> {
  const { resumeId, signal, onProgress } = options
  const status = resumeId
    ? await requestJson<UploadStatus>(`/library/uploads/${encodeURIComponent(resumeId.trim())}`, { signal })
    : await requestJson<UploadStatus>('/library/uploads', jsonPost({ filename: file.name, byte_size: file.size }, signal))
  if (file.size < 1 || status.byte_size !== file.size) throw new ApiError(409, 'resume_size_mismatch', '续传要求选回字节数相同的原件。')
  if (status.status === 'rejected') throw new ApiError(409, 'upload_rejected', '此前上传已被拒绝，请新建上传。')
  if (!Number.isSafeInteger(status.part_size) || status.part_size < 1 || !Array.isArray(status.received)) {
    throw new ApiError(0, 'invalid_upload_status', '服务没有返回有效的分片规格。')
  }
  const total = Math.ceil(file.size / status.part_size)
  onProgress?.(status, 0, total)
  const received = await verifyResume(file, status, total, signal)
  onProgress?.(status, received.size, total)
  if (status.status === 'complete') {
    if (!status.asset_sha256 || received.size !== total) throw new ApiError(409, 'resume_unverifiable', '归档的完整性无法通过现有分片核对。')
    return status
  }
  const uploadPath = `/library/uploads/${encodeURIComponent(status.upload_id)}` as const
  for (let i = 0; i < total; i++) {
    if (received.has(i)) continue
    signal?.throwIfAborted()
    const part = partSlice(file, status.part_size, i)
    const sha256 = await chunkDigest(part)
    const result = await requestRaw(`${uploadPath}/parts/${i}`, {
      method: 'PUT', signal, body: part,
      headers: { 'Content-Type': 'application/octet-stream', 'X-Chunk-SHA256': sha256 },
    })
    if (result.status !== 204) throw new ApiError(result.status, 'invalid_upload_receipt', '服务未确认此分片。')
    received.add(i)
    onProgress?.(status, received.size, total)
  }
  const completed = await requestJson<UploadStatus>(`${uploadPath}/complete`, { method: 'POST', signal })
  if (completed.status !== 'complete' || !completed.asset_sha256) {
    throw new ApiError(0, 'archive_not_confirmed', '服务未确认原件已归档。')
  }
  return completed
}
