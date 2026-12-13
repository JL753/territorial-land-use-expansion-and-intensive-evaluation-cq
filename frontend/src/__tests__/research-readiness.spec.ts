import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, disposePinia } from 'pinia'
import { analysisApi, type Availability } from '../api/analysis'
import { useCatalogHeadStore } from '../stores/catalogHead'
import ResearchReadiness from '../components/overview/ResearchReadiness.vue'

const fixture = (snapshot_id: number): Availability => ({
  snapshot_id,
  templates: [
    { kind: 'expansion', available: true, reasons: [] },
    { kind: 'intensive', available: false, reasons: ['缺少同边界版本的扩张面积运行', '统计面板年份不匹配'] },
    { kind: 'association', available: false, reasons: ['缺少可比较的扩张与集约运行'] },
  ],
  boundary_editions: [{ id: 1, label: '重庆县级边界', county_count: 38 }],
  raster_products: [{ product: 'CLCD', legend_digest: 'digest', years: [2015, 2020, 2022], built_class: 8 }],
  panel_years: [2015, 2020],
  runs: [],
})

it('displays actual snapshot inputs and template-specific missing requirements', async () => {
  const pinia = createPinia()
  useCatalogHeadStore(pinia).head = { snapshot_id: 7, revision: 3 }
  const read = vi.spyOn(analysisApi, 'availability').mockResolvedValue(fixture(7))
  const view = mount(ResearchReadiness, { global: { plugins: [pinia], stubs: { RouterLink: true } } })
  try {
    await flushPromises()
    expect(read).toHaveBeenCalledWith(7, expect.any(AbortSignal))
    expect(view.get('[data-testid="research-readiness"]').text()).toContain('1')
    expect(view.get('[data-template-readiness="expansion"]').attributes('data-ready')).toBe('true')
    expect(view.get('[data-template-readiness="intensive"]').text()).toContain('统计面板年份不匹配')
    expect(view.get('[data-template-readiness="association"]').text()).toContain('缺少可比较的扩张与集约运行')
  } finally { view.unmount(); disposePinia(pinia); vi.restoreAllMocks() }
})

it('does not display readiness from a previous snapshot after the active snapshot changes', async () => {
  const pinia = createPinia()
  const store = useCatalogHeadStore(pinia)
  store.head = { snapshot_id: 7, revision: 3 }
  const read = vi.spyOn(analysisApi, 'availability').mockImplementation(async (id) => fixture(id))
  const view = mount(ResearchReadiness, { global: { plugins: [pinia], stubs: { RouterLink: true } } })
  try {
    await flushPromises()
    store.head = { snapshot_id: 8, revision: 4 }
    await flushPromises()
    expect(read).toHaveBeenCalledWith(8, expect.any(AbortSignal))
    expect(view.text()).toContain('快照 #8')
  } finally { view.unmount(); disposePinia(pinia); vi.restoreAllMocks() }
})
