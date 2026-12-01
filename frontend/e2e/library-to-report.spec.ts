import { expect, test } from '@playwright/test'
import { LIB, loginAt, syntheticFixtures } from './fixtures'
import { head, importBaseline, importMixed, showHead, verifyDuplicate } from './library-flow'
import { confirmNumbers, runResearch, verifyEmpty, verifyExports } from './research-flow'

// This intentionally starts with a real browser navigation, not a localStorage/session mock.
test('资料页要求真实 Django 会话；空目录不能启动专题', async ({ page, request }) => {
  expect((await request.get(`${LIB}/current`)).status()).toBe(401)
  await loginAt(page)
  await expect(page.getByRole('heading', { name: '数据接入中心', level: 1 })).toBeVisible()
  const initial = await head(page)
  expect(initial).toMatchObject({ snapshot_id: expect.any(Number), revision: 0 })
  await showHead(page, initial)
  await verifyEmpty(page, initial.snapshot_id)
})

test('合成原件从入库、增量快照到三种科研成果', async ({ page }) => {
  const files = syntheticFixtures()
  await loginAt(page)
  const { baseline, edition } = await test.step('上传真实边界、两期栅格和断点续传的统计面板', () => importBaseline(page, files))
  await showHead(page, baseline)
  const mixed = await test.step('混合追加发布 2022 年，保留候选冲突和同名异件', () => importMixed(page, files, edition))
  const current = await head(page)
  expect(current.snapshot_id).toBe(mixed.batch.result_snapshot_id)
  expect(current.revision).toBeGreaterThan(baseline.revision)
  await showHead(page, current)
  await test.step('同一请求和同一内容的重传不会重复发布', () => verifyDuplicate(page, files, mixed))

  const runs = await test.step('从界面提交三个专题，交由真实 worker 发布', () => runResearch(page, current.snapshot_id, files))
  const net = await test.step('用同会话 API 核对科学真值、图表数据和区划关联', () => confirmNumbers(page, files, runs))
  await test.step('从历史选择运行，下载并核对 CSV 和报告', () => verifyExports(page, runs, net))
})
