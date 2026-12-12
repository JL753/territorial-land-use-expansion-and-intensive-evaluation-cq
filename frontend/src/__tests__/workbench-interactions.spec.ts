import { mount } from '@vue/test-utils'
import YearTimeline from '../components/map/YearTimeline.vue'
import ReplyComposer from '../components/assistant/ReplyComposer.vue'
import ReportSearch from '../components/reports/ReportSearch.vue'

it('seeks only actual metric years instead of inventing intermediate periods', async () => {
  const view = mount(YearTimeline, { props: { years: [2022, 2015, 2020], year: 2020 } })
  try {
    await view.get('button[aria-label="上一期"]').trigger('click')
    expect(view.emitted('change')).toEqual([[2015]])
    await view.get('input[type="range"]').setValue('2')
    expect(view.emitted('change')).toEqual([[2015], [2022]])
  } finally { view.unmount() }
})

it('inserts assistant prompts without sending requests or approving cloud sharing', async () => {
  const view = mount(ReplyComposer, { props: {
    snapshot: 4, run: null, status: null, busy: false, scopeBusy: false, pinnedRun: null,
    snapshots: [{ id: 4, summary: '测试' }], runs: [], moreSnapshots: false, moreRuns: false, scopeProblem: '',
  } })
  try {
    const button = view.get('[aria-label="研究提问模板"] button')
    await button.trigger('click')
    expect((view.get('textarea').element as HTMLTextAreaElement).value).toContain('覆盖范围')
    expect(view.emitted('send')).toBeUndefined()
    expect(view.get('button[data-action="send-reply"]').attributes('disabled')).toBeDefined()
  } finally { view.unmount() }
})

it('applies the actual active snapshot as a report filter and can clear it', async () => {
  const view = mount(ReportSearch, { props: { activeSnapshot: 23 } })
  try {
    const button = view.findAll('button').find((item) => item.text().includes('仅活动快照'))!
    await button.trigger('click')
    expect(view.emitted('apply')?.[0]?.[0]).toMatchObject({ snapshot_id: 23 })
    expect((view.get('input[name="snapshot_id"]').element as HTMLInputElement).value).toBe('23')
    await view.findAll('button').find((item) => item.text() === '清除条件')!.trigger('click')
    expect(view.emitted('apply')?.[1]?.[0]).toEqual({})
  } finally { view.unmount() }
})
