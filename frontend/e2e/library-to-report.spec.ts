import { expect, test } from '@playwright/test'
import { assistantJourney } from './assistant-flow'
import { AGENT, LIB, loginAt, relogin, syntheticFixtures } from './fixtures'
import { head, importBadFile, importBaseline, importMixed, rollbackAndReapply, showHead, verifyDuplicate } from './library-flow'
import { confirmNumbers, reproduce, runResearch, verifyChartUi, verifyEmpty, verifyExports } from './research-flow'

// This intentionally starts with a real browser navigation, not a localStorage/session mock.
test('资料页要求真实 Django 会话；空目录不能启动专题；写接口要求 CSRF', async ({ page, request }) => {
  expect((await request.get(`${LIB}/current`)).status()).toBe(401)
  expect((await request.get(`${AGENT}/status`)).status()).toBe(401)
  await loginAt(page)
  await expect(page.getByRole('heading', { name: '数据接入中心', level: 1 })).toBeVisible()
  const initial = await head(page)
  expect(initial).toMatchObject({ snapshot_id: expect.any(Number), revision: 0 })
  await showHead(page, initial)
  await verifyEmpty(page, initial.snapshot_id)
  expect((await page.request.post(`${AGENT}/threads`, { data: { title: 'x' } })).status()).toBe(403)
})

test('合成原件从入库、增量快照、科研、AI 到回滚与复算', async ({ page }) => {
  test.setTimeout(900_000)
  const files = syntheticFixtures()
  await loginAt(page)
  const { baseline, edition } = await test.step('真实边界、两期栅格与断点续传面板入库', () => importBaseline(page, files))
  await showHead(page, baseline)
  const mixed = await test.step('混合追加发布 2022 年，保留候选冲突和同名异件', () => importMixed(page, files, edition))
  await showHead(page, await head(page))
  await test.step('同一请求与同一内容的重传不重复发布；旧修订被拒绝', () => verifyDuplicate(page, files, mixed))
  await test.step('无法解析的原件批次失败且不标为可重试', () => importBadFile(page, files, edition))
  const current = await head(page)
  expect(current.snapshot_id).toBe(mixed.batch.result_snapshot_id)
  const runs = await test.step('从界面提交三个专题，交由真实 worker 发布', () => runResearch(page, current.snapshot_id, files))
  const net = await test.step('同会话 API 核对科学真值、图表、证据与区划关联', () => confirmNumbers(page, files, runs))
  await test.step('下载并核对 CSV 和报告', () => verifyExports(page, runs, net))
  await test.step('图表真实渲染、表格视图、区县联动与地图模式', () => verifyChartUi(page, files, runs))
  await test.step('AI 工作台真实工具链、SSE 重放、引文与受控模型失联', () => assistantJourney(page, files, runs))
  await test.step('回滚资料后同一输入须明确重新采用', () => rollbackAndReapply(page, files, edition, mixed, baseline.snapshot_id))
  await test.step('退出并重新登录后按原快照复算结果不变', async () => {
    await relogin(page, '/analysis')
    await reproduce(page, runs.expansion, 'net_area_km2')
  })
})
