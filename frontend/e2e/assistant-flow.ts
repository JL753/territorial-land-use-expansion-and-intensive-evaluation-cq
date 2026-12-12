import { expect, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import type { AgentPage, Message, ThreadExport } from '../src/api/agent'
import { AGENT, API, FAILURE_QUESTION, RUNS, SUCCESS_ANSWER, json, required, type SyntheticFixtures } from './fixtures'
import type { Research } from './research-flow'

const composer = (page: Page) => page.getByTestId('assistant-composer')
const trace = (page: Page) => page.locator('li[data-event]')
const question = '请查询所选运行 2020 年的集约利用排名并核对来源。'

export async function assistantJourney(page: Page, files: SyntheticFixtures, runs: Research) {
  await page.goto('/assistant')
  await expect(page.getByRole('heading', { name: 'AI 研究助手', level: 1 })).toBeVisible()
  await expect(page.getByTestId('assistant-local-status')).toHaveAttribute('data-state', 'available')
  const head = await json<{ snapshot_id: number; revision: number }>(await page.request.get(`${API}/library/current`))
  await expect(page.getByTestId('assistant-current-version'))
    .toHaveText(`活动快照 #${head.snapshot_id} · 目录修订 ${head.revision}`)

  await page.getByLabel('新会话标题（选填）', { exact: true }).fill('合成验收会话')
  await page.locator('[data-action=create-thread]').click()
  await expect(composer(page)).toBeVisible()
  await expect(page.locator('button[data-thread]').filter({ hasText: '合成验收会话' })).toHaveAttribute('aria-current', 'true')

  await composer(page).locator('select[name=snapshot_id]').selectOption(String(runs.intensive.snapshot_id))
  await composer(page).locator('select[name=run_id]').selectOption(String(runs.intensive.run_id))
  await expect(page.getByTestId('assistant-pinned-run')).toContainText(runs.intensive.method_version)
  await composer(page).locator('textarea[name=text]').fill(question)
  await composer(page).locator('[data-action=send-reply]').click()
  await expect(page.getByTestId('assistant-reply-status')).toHaveAttribute('data-state', 'succeeded', { timeout: 30_000 })
  await expect(page.getByTestId('assistant-reply-text')).toContainText(SUCCESS_ANSWER)
  await expect(trace(page)).toHaveCount(3)
  await expect(trace(page).nth(0)).toContainText('ranking')
  await expect(trace(page).nth(0)).toContainText('空间研究')
  await expect(trace(page).nth(1)).toContainText('已返回')
  await expect(trace(page).nth(1)).toContainText(runs.intensive.method_version)
  await expect(trace(page).nth(2)).toContainText('后台已完成')

  await page.locator('[data-action=verify-citation]').click()
  const sources = page.getByTestId('assistant-citation-sources')
  await expect(sources).toContainText(files.truth.rank_2020[0])
  await expect(sources).toContainText('2020 · topsis_rank · ' + runs.intensive.method_version)
  await expect(sources.getByRole('link', { name: /^下载原件 / })).not.toHaveCount(0)
  await page.locator('[data-action=open-map]').click()
  await expect(page.getByRole('heading', { name: '三维空间', level: 1 })).toBeVisible()
  await page.getByRole('button', { name: '结果表', exact: true }).click()
  const mapRows = page.getByRole('region', { name: '分析结果表' }).locator('tbody tr')
  await expect(mapRows).toHaveCount(3)
  await expect(page.locator(`button[data-region="${files.truth.rank_2020[0]}"]`)).toHaveAttribute('aria-pressed', 'true')

  // A new login cannot read the real thread resources, downloads, or streams.
  const browser = page.context().browser()
  if (!browser) throw new Error('The E2E page must belong to a real browser')
  const anonymous = await browser.newContext({ baseURL: required('LAND_E2E_BASE_URL') })
  try {
    const thread = (await json<AgentPage<Message>>(await page.request.get(`${AGENT}/threads`))).results
    expect(thread).toHaveLength(1)
    const messages = await json<AgentPage<Message>>(await page.request.get(`${AGENT}/threads/${thread[0].id}/messages`))
    expect(messages.results.map((entry) => entry.role)).toEqual(['user', 'assistant'])
    expect((await anonymous.request.get(`${AGENT}/threads/${thread[0].id}/messages`)).status()).toBe(401)
    expect((await anonymous.request.get(`${AGENT}/threads/${thread[0].id}/export`)).status()).toBe(401)
    const stream = `${AGENT}/threads/${thread[0].id}/stream`
    expect((await anonymous.request.get(stream, { params: { request_id: messages.results[1].request_id } })).status()).toBe(401)
    expect((await anonymous.request.get(`${RUNS}/${runs.expansion.run_id}/export/csv`)).status()).toBe(401)
  } finally { await anonymous.close() }

  // Reload the page: the persisted SSE stream replays the same action/result/done without a new model call.
  await page.goto('/assistant')
  await page.locator('button[data-thread]').filter({ hasText: '合成验收会话' }).click()
  await page.getByRole('button', { name: '读取调用记录' }).first().click()
  await expect(page.getByTestId('assistant-reply-status')).toHaveAttribute('data-state', 'succeeded')
  await expect(trace(page)).toHaveCount(3)

  const [file] = await Promise.all([page.waitForEvent('download'), page.locator('[data-action=export-thread]').click()])
  expect(await file.failure()).toBeNull()
  const exported = JSON.parse(readFileSync(await file.path(), 'utf8')) as ThreadExport
  expect(exported.count).toBe(2)
  expect(exported.messages[0]).toMatchObject({ role: 'user', text: question, run_id: runs.intensive.run_id })
  expect(exported.messages[1]).toMatchObject({ role: 'assistant', text: SUCCESS_ANSWER, snapshot_id: runs.intensive.snapshot_id })

  await page.locator('[data-action=open-audit]').click()
  const audit = page.getByTestId('assistant-audit')
  await expect(audit.locator('li[data-audit-state]')).not.toHaveCount(0)
  const [ledger] = await Promise.all([page.waitForEvent('download'), audit.locator('[data-action=export-audit]').click()])
  const records = JSON.parse(readFileSync(await ledger.path(), 'utf8')) as { count: number; records: { state: string; model: string }[] }
  expect(records.records.some((entry) => entry.state === 'succeeded' && entry.model === `land-e2e-${required('LAND_E2E_RUN_ID')}:test`)).toBe(true)
  await page.locator('[data-action=open-audit]').click()

  // Controlled provider failure: no cloud fallback, the failure is recorded and surfaced.
  await composer(page).locator('textarea[name=text]').fill(FAILURE_QUESTION)
  await composer(page).locator('[data-action=send-reply]').click()
  await expect(page.getByTestId('assistant-reply-status')).toHaveAttribute('data-state', 'failed')
  await expect(trace(page)).toHaveCount(2)
  await expect(trace(page).nth(0)).toContainText('local_model_unavailable')
  await expect(trace(page).nth(0)).toContainText('未调用云端')
  await expect(trace(page).nth(1)).toContainText('后台已结束 · 失败')
  await expect(composer(page).getByRole('radio', { name: /本地 Ollama/ })).toBeChecked()
  await expect(composer(page).getByRole('radio', { name: /云端/ })).toBeDisabled()
}
