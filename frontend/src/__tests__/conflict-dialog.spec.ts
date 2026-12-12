import { flushPromises, mount } from '@vue/test-utils'
import { ApiError } from '../api/http'
import { libraryApi } from '../api/library'
import ConflictsPanel from '../components/library/ConflictsPanel.vue'

const conflict = {
  conflict_id: 15, region_code: '990101', boundary_label: '合成区划', year: 2020,
  indicator_key: 'gdp', unit: '万元', applicable: true, current: null,
  candidates: [{ fact_id: 31, value_text: '2', evidence: [], evidence_ids: [] }],
}

it('取消冲突对话框不写入；重新核对后仅提交一次固定修订，过时则要求重新确认', async () => {
  const methods = HTMLDialogElement.prototype
  const descriptors = ['showModal', 'close'].map((key) => Object.getOwnPropertyDescriptor(methods, key))
  const show = vi.fn(function (this: HTMLDialogElement) { this.open = true })
  const close = vi.fn(function (this: HTMLDialogElement) { this.open = false })
  Object.defineProperties(methods, { showModal: { configurable: true, value: show }, close: { configurable: true, value: close } })
  const conflicts = vi.spyOn(libraryApi, 'conflicts').mockResolvedValue({ snapshot_id: 12, revision: 7, count: 1, next: null, results: [conflict] })
  const resolve = vi.spyOn(libraryApi, 'resolve').mockRejectedValue(new ApiError(409, 'stale_catalog', '目录修订已变化'))
  const view = mount(ConflictsPanel, { props: { epoch: 0 } })
  try {
    await flushPromises()
    const choose = view.get('article button')
    await choose.trigger('click')
    expect(show).toHaveBeenCalledTimes(1)
    const modal = view.get('dialog[open]')
    expect(modal.text()).toContain('修订 7')
    await modal.trigger('cancel')
    expect(close).toHaveBeenCalledTimes(1)
    expect(resolve).not.toHaveBeenCalled()
    await choose.trigger('click')
    await view.get('dialog input').setValue('核对合成原件位置')
    await view.get('dialog button[data-decision="accept"]').trigger('click')
    await flushPromises()
    expect(resolve).toHaveBeenCalledExactlyOnceWith(15, {
      decision: 'accept', candidate_id: 31, reason: '核对合成原件位置', expected_revision: 7,
    }, expect.any(AbortSignal))
    expect(view.find('dialog[open]').exists()).toBe(false)
    expect(view.get('[role="alert"]').text()).toContain('不会自动重提')
    expect(conflicts).toHaveBeenCalledTimes(2)
  } finally {
    view.unmount()
    vi.restoreAllMocks()
    for (const [index, key] of ['showModal', 'close'].entries()) {
      const descriptor = descriptors[index]
      if (descriptor) Object.defineProperty(methods, key, descriptor)
      else Reflect.deleteProperty(methods, key)
    }
  }
})
