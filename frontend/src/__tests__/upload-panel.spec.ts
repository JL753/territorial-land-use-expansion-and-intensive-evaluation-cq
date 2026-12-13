import { createPinia, disposePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { libraryApi, type Inspection } from '../api/library'
import * as uploads from '../api/uploadFile'
import UploadPanel from '../components/library/UploadPanel.vue'
import { useToastStore } from '../stores/toasts'

const ready = '00000000-0000-4000-8000-000000000001'
const pending = '00000000-0000-4000-8000-000000000002'

afterEach(() => vi.restoreAllMocks())

it('同次选择中缺少声明的原件留待核对，不阻止独立且声明齐备的边界入库', async () => {
  const boundary = new File(['{}'], '合成边界.geojson')
  const unknown = new File(['?'], '需核对.csv')
  vi.spyOn(uploads, 'archiveFile').mockImplementation(async (file) => ({
    upload_id: file.name === boundary.name ? ready : pending,
    filename: file.name, byte_size: file.size, part_size: 16, status: 'complete', received: [],
    asset_sha256: (file.name === boundary.name ? 'a' : 'b').repeat(64),
  }))
  const inspect = vi.spyOn(libraryApi, 'inspect').mockImplementation(async (id): Promise<Inspection> =>
    id === ready ? { kind: 'boundary', format: 'GeoJSON', declarations: { edition_label: '合成区划版' }, columns: [], hints: [], raster_preview: null }
      : { kind: null, format: null, declarations: {}, columns: [], hints: ['需要核对原件类型'], raster_preview: null })
  const queue = vi.spyOn(libraryApi, 'queue').mockResolvedValue({ batch_id: 23, job_id: null })
  const pinia = createPinia()
  const page = mount(UploadPanel, { global: { plugins: [pinia] }, props: { editions: [] } })
  try {
    const chooser = page.get('input[type=file]')
    Object.defineProperty(chooser.element, 'files', { configurable: true, value: [unknown, boundary] })
    await chooser.trigger('change')
    await flushPromises()

    expect(inspect.mock.calls.map(([id]) => id).sort()).toEqual([ready, pending])
    expect(queue).toHaveBeenCalledTimes(1)
    const [manifest] = queue.mock.calls[0]!
    expect(manifest.upload_ids).toEqual([ready])
    expect(Object.keys(manifest.declarations)).toEqual([ready])
    expect(manifest.declarations[ready]).toMatchObject({ kind: 'boundary', edition_label: '合成区划版' })
    expect(page.emitted('queued')).toEqual([[{ batch_id: 23, job_id: null }]])
    expect(useToastStore(pinia).notice).toMatchObject({ tone: 'success', text: expect.stringContaining('已受理批次 #23') })
    expect(page.text()).toContain(unknown.name)
  } finally {
    page.unmount()
    disposePinia(pinia)
  }
})
