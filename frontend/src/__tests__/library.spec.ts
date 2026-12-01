/// <reference types="node" />
import { File } from 'node:buffer'
import { createHash, webcrypto } from 'node:crypto'
import { archiveFile, chunkDigest } from '../api/uploadFile'

const digest = (text: string) => createHash('sha256').update(text).digest('hex')
const json = (value: unknown) => new Response(JSON.stringify(value), { headers: { 'Content-Type': 'application/json' } })
const id = 'f39ea2ca-2671-4341-b8c2-bed06f80fabf'
const status = {
  upload_id: id, status: 'open', filename: 'a.csv', byte_size: 6, part_size: 3,
  received: [{ index: 0, sha256: digest('abc') }], asset_sha256: null,
}

beforeEach(() => vi.stubGlobal('crypto', webcrypto))
afterEach(() => vi.unstubAllGlobals())

describe('资料上传分片续传', () => {
  it('已存在的块先核对，不重传；仅上传缺块再归档', async () => {
    const fetchApi = vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname
      if (path.endsWith(`/uploads/${id}`)) return json(status)
      if (path.endsWith('/parts/1')) {
        expect(request.method).toBe('PUT')
        expect(await request.text()).toBe('def')
        expect(request.headers.get('X-Chunk-SHA256')).toBe(digest('def'))
        return new Response(null, { status: 204 })
      }
      if (path.endsWith('/complete')) return json({ ...status, status: 'complete', asset_sha256: digest('abcdef') })
      throw new Error('重复传输了已确认块')
    })
    vi.stubGlobal('fetch', fetchApi)
    // Node's File supplies the browser Blob methods to this jsdom test.
    const file = new File(['abcdef'], 'renamed.csv') as unknown as globalThis.File
    expect(await chunkDigest(file.slice(0, 3))).toBe(digest('abc'))
    await expect(archiveFile(file, { resumeId: id })).resolves.toMatchObject({ asset_sha256: digest('abcdef') })
    expect(fetchApi).toHaveBeenCalledTimes(3)
  })

  it('相同文件名和大小不能让不同内容续传', async () => {
    const fetchApi = vi.fn(async () => json(status))
    vi.stubGlobal('fetch', fetchApi)
    const file = new File(['baddef'], 'a.csv') as unknown as globalThis.File
    await expect(archiveFile(file, { resumeId: id })).rejects.toMatchObject({ code: 'resume_content_mismatch' })
    expect(fetchApi).toHaveBeenCalledTimes(1)
  })
})
