import { expect, type Locator, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import type { Availability, Charts, MapPage, Page as RowsPage, ResultRow, Run, RunEvidence, RunKind, RunReceipt } from '../src/api/analysis'
import { A, API, RUNS, json, responseFrom, type SyntheticFixtures } from './fixtures'

const titles: Record<RunKind, string> = { expansion: '建设用地扩张', intensive: '集约利用评价', association: '扩张与集约关联' }
const templates = (page: Page) => page.getByRole('group', { name: '专题模板' })
const choose = (page: Page, kind: RunKind) => templates(page).getByRole('button', { name: new RegExp(titles[kind]) }).click()
const submit = (page: Page) => page.getByRole('button', { name: '提交研究任务', exact: true })
const years = async (page: Page) => {
  for (const name of ['2015', '2020']) await page.getByRole('checkbox', { name, exact: true }).check()
}
export const runDetail = async (page: Page, id: number) => json<Run>(await page.request.get(`${RUNS}/${id}`))

export async function waitRun(page: Page, id: number, status: Run['status'] = 'succeeded') {
  await expect.poll(async () => (await runDetail(page, id)).status, { message: `run #${id} must finish` })
    .toMatch(/^(succeeded|failed)$/)
  const run = await runDetail(page, id)
  expect(run.status, JSON.stringify(run.error)).toBe(status)
  return run
}

export const runPanel = (page: Page, run: Run) => page.getByRole('region', { name: run.title, exact: true })
export const runIdentity = (panel: Locator, run: Run) => panel.getByRole('paragraph')
  .filter({ hasText: `运行 #${run.run_id} · 快照 #${run.snapshot_id} · ${run.method_version}` })

async function uiRun(page: Page, action: Locator = submit(page), path = RUNS) {
  const [response] = await Promise.all([responseFrom(page, 'POST', path), action.click()])
  const ticket = await json<RunReceipt>(response, 202)
  const run = await waitRun(page, ticket.run_id)
  const panel = runPanel(page, run)
  await expect(runIdentity(panel, run)).toBeVisible()
  await expect(panel.getByRole('region', { name: '运行进度' }).getByRole('listitem').filter({ hasText: '发布成果' })).toContainText('已完成')
  return run
}

export async function verifyEmpty(page: Page, snapshot: number) {
  await page.goto('/analysis')
  await expect(page.getByRole('heading', { name: '分析实验室', level: 1 })).toBeVisible()
  const availability = await json<Availability>(await page.request.get(`${API}/analysis/availability`, { params: { snapshot_id: snapshot } }))
  expect(availability.templates).toHaveLength(3)
  expect(availability.templates.every((item) => !item.available && item.reasons.length > 0)).toBe(true)
  await expect(templates(page).getByRole('button', { name: /建设用地扩张.*输入未齐/ })).toBeVisible()
  await expect(submit(page)).toBeDisabled()
}

export async function runResearch(page: Page, baseline: number, files: SyntheticFixtures) {
  await page.goto('/analysis')
  await choose(page, 'expansion')
  await years(page)
  const expansion = await uiRun(page)
  expect(expansion).toMatchObject({ snapshot_id: baseline, kind: 'expansion', region_codes: Object.keys(files.counties), available_years: [2015, 2020] })

  await choose(page, 'intensive')
  await page.getByRole('combobox', { name: '单期面积来源', exact: true }).selectOption(String(expansion.run_id))
  await years(page)
  const intensive = await uiRun(page)
  expect(intensive).toMatchObject({ snapshot_id: baseline, kind: 'intensive', parameters: { area_run_id: expansion.run_id, weight_mode: 'entropy' } })

  await choose(page, 'association')
  await page.getByRole('combobox', { name: '扩张来源', exact: true }).selectOption(String(expansion.run_id))
  await page.getByRole('combobox', { name: '集约来源', exact: true }).selectOption(String(intensive.run_id))
  await page.getByRole('combobox', { name: '比较末年', exact: true }).selectOption('2020')
  const association = await uiRun(page)
  expect(association).toMatchObject({ snapshot_id: baseline, kind: 'association', parameters: { year: 2020 } })
  await expect(page.getByRole('button', { name: '空间自相关', exact: true })).toBeVisible()
  await page.getByRole('button', { name: '空间自相关', exact: true }).click()
  await expect(page.getByRole('region', { name: '全局与局部空间自相关诊断' })).toBeVisible()
  await expect(page.getByText('当前有效邻接样本不足或指标为常数，暂无局部 LISA 结果。')).toBeVisible()
  await expect(page.getByText(/孤岛区县：/).first()).toBeVisible()
  return { expansion, intensive, association }
}
export type Research = Awaited<ReturnType<typeof runResearch>>

export async function rows(page: Page, run: Run, metric: string, county?: string) {
  const params = { year: '2020', metric, ...(county ? { region_code: county } : {}) }
  return (await json<RowsPage<ResultRow>>(await page.request.get(`${RUNS}/${run.run_id}/rows`, { params }))).results
}

export async function confirmNumbers(page: Page, files: SyntheticFixtures, runs: Research) {
  const { expansion, intensive, association } = runs
  const truth = files.truth.expansion[A]
  for (const [metric, expected] of [['start_area_km2', truth.initial_built * files.truth.pixel_area_km2],
    ['end_area_km2', truth.final_built * files.truth.pixel_area_km2], ['gain_area_km2', truth.gains * files.truth.pixel_area_km2],
    ['loss_area_km2', truth.losses * files.truth.pixel_area_km2], ['net_area_km2', truth.net_km2]] as const) {
    const interval = await rows(page, expansion, metric, A)
    expect(interval).toHaveLength(1)
    expect(interval[0]).toMatchObject({ region_code: A, start_year: 2015, year: 2020, unit: 'km²' })
    expect(interval[0].value).toBeCloseTo(expected, 12)
  }
  const [net] = await rows(page, expansion, 'net_area_km2', A)
  const evidence = await json<RunEvidence>(await page.request.get(`${RUNS}/${expansion.run_id}/evidence`, { params: { evidence_key: net.evidence_key } }))
  expect(evidence).toMatchObject({ run_id: expansion.run_id, snapshot_id: expansion.snapshot_id, method_version: expansion.method_version,
    details: { coverage: { owned: truth.common_pixels, valid: truth.common_pixels, status: 'complete' },
      window_summary: { start: truth.initial_built, end: truth.final_built, gain: truth.gains, loss: truth.losses } } })
  expect(evidence.inputs.map((source) => source.asset_sha256)).toEqual(expect.arrayContaining([
    files.sha('raster_2015'), files.sha('raster_2020'), files.sha('boundary'),
  ]))
  const map = await json<MapPage>(await page.request.get(`${RUNS}/${expansion.run_id}/map`, { params: { metric: 'net_area_km2', year: 2020 } }))
  expect(map).toMatchObject({ count: 3, snapshot_id: expansion.snapshot_id, boundary_edition_id: expansion.boundary_edition_id })
  expect(map.features.find((item) => item.properties.region_code === A)?.properties).toMatchObject({ ...net, name: files.counties[A] })

  const scores = await rows(page, intensive, 'topsis_score')
  expect(scores.map((row) => row.region_code).sort()).toEqual(Object.keys(files.counties).sort())
  for (const score of scores) expect(score.value).toBeCloseTo(files.truth.scores_2020[score.region_code], 12)
  const intensiveCharts = await json<Charts>(await page.request.get(`${RUNS}/${intensive.run_id}/charts`))
  expect(intensiveCharts.ranking.filter((row) => row.year === 2020).map((row) => [row.region_code, row.value]))
    .toEqual(files.truth.rank_2020.map((code, i) => [code, i + 1]))
  expect(intensiveCharts.sensitivity?.combinations).toBe(66)

  const chart = await json<Charts>(await page.request.get(`${RUNS}/${association.run_id}/charts`))
  expect(chart.association).toMatchObject({ n: files.truth.association.n, interpretation: files.truth.association.interpretation })
  expect(chart.association?.rho).toBeCloseTo(files.truth.association.rho, 12)
  expect(chart.scatter.map((point) => point.region_code).sort()).toEqual(Object.keys(files.counties).sort())
  expect(chart.spatial_autocorrelation).toMatchObject({
    available: true, weights: 'queen_contiguity_row_standardized', permutations: 999,
  })
  expect(chart.spatial_autocorrelation?.expansion_intensity_pct.global_moran.n).toBe(0)
  expect(chart.spatial_autocorrelation?.expansion_intensity_pct.islands).toEqual(Object.keys(files.counties).sort())
  expect(chart.spatial_autocorrelation?.intensive_score.local).toHaveLength(0)
  const lisaMap = await json<MapPage>(await page.request.get(`${RUNS}/${association.run_id}/map`, {
    params: { metric: 'local_moran_i_expansion', year: 2020 },
  }))
  expect(lisaMap).toMatchObject({ run_id: association.run_id, year: 2020, metric: 'local_moran_i_expansion' })
  expect(lisaMap.features).toHaveLength(Object.keys(files.counties).length)
  expect(lisaMap.features.every((feature) => feature.properties.value === null)).toBe(true)
  return net
}

export async function selectHistory(page: Page, run: Run) {
  const escaped = run.title.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  await page.getByRole('region', { name: '运行历史' }).getByRole('button', { name: new RegExp(`${escaped}.*#${run.run_id} · 快照 #${run.snapshot_id}$`) }).click()
  const panel = runPanel(page, run)
  await expect(panel.getByRole('button', { name: '按原快照复算', exact: true })).toBeVisible()
  await expect(runIdentity(panel, run)).toBeVisible()
}

export async function downloadText(page: Page, locator: Locator) {
  const [file] = await Promise.all([page.waitForEvent('download'), locator.click()])
  expect(await file.failure()).toBeNull()
  return readFileSync(await file.path(), 'utf8')
}

export async function verifyExports(page: Page, runs: Research, net: ResultRow) {
  const { expansion, association } = runs
  await selectHistory(page, association)
  const report = await downloadText(page, page.getByRole('link', { name: '下载报告', exact: true }))
  for (const text of [`输入快照：${association.snapshot_id}`, association.method_version, '有效匹配 3 县', '不证明因果',
    '空间自相关诊断', "Global Moran's I", 'Benjamini-Hochberg FDR']) {
    expect(report).toContain(text)
  }
  await selectHistory(page, expansion)
  const expansionReport = await downloadText(page, page.getByRole('link', { name: '下载报告', exact: true }))
  expect(expansionReport).toContain('建设用地扩张空间特征')
  expect(expansionReport).toContain('四邻域')
  const csv = await downloadText(page, page.getByRole('link', { name: '下载 CSV', exact: true }))
  // This synthetic export has no quoted cells: all identifiers and units are fixed and contain no commas.
  const [header, ...lines] = csv.trim().split(/\r?\n/).map((line) => line.split(','))
  expect(lines.every((line) => line.length === header.length)).toBe(true)
  const fields = lines.map((columns) => Object.fromEntries(header.map((name, index) => [name, columns[index]])))
  expect(fields.some((row) => row.metric === 'adjacent_pixels')).toBe(true)
  expect(fields.some((row) => row.metric === 'displacement_m')).toBe(true)
  const row = fields.find((record) => record.region_code === A && record.metric === 'net_area_km2')
  expect(row).toMatchObject({ evidence_key: net.evidence_key, run_id: String(expansion.run_id), snapshot_id: String(expansion.snapshot_id),
    method_version: expansion.method_version, boundary_edition_id: String(expansion.boundary_edition_id), year: '2020', start_year: '2015', unit: 'km²' })
  expect(Number(row?.value)).toBeCloseTo(Number(net.value), 12)
}

export async function reproduce(page: Page, original: Run, metric: string) {
  await selectHistory(page, original)
  const repeated = await uiRun(page, page.getByRole('button', { name: '按原快照复算', exact: true }), `${RUNS}/${original.run_id}/rerun`)
  expect(repeated.run_id).not.toBe(original.run_id)
  expect(repeated).toMatchObject({ snapshot_id: original.snapshot_id, method_version: original.method_version, parameters: original.parameters })
  expect(await runDetail(page, original.run_id)).toMatchObject({ artifacts: original.artifacts })
  const values = async (run: Run) => (await rows(page, run, metric)).map(({ region_code, year, start_year, value, unit }) =>
    ({ region_code, year, start_year, value, unit }))
  expect(await values(repeated)).toEqual(await values(original))
}

async function mapModeState(page: Page, mode: '3d' | '2d'): Promise<'ready' | 'fallback'> {
  const surface = page.locator(`.map-surface[data-map-renderer="${mode}"]`)
  await expect(surface).toBeVisible()
  let state: 'ready' | 'fallback' | 'waiting' = 'waiting'
  await expect.poll(async () => {
    if (await surface.getAttribute('data-map-ready') === 'true') return state = 'ready'
    if (await page.getByRole('alert').filter({ hasText: '未能渲染' }).count()) return state = 'fallback'
    return state = 'waiting'
  }, { timeout: 30_000, message: `${mode} map must render or fall back honestly` }).toMatch(/^(ready|fallback)$/)
  return state as 'ready' | 'fallback'
}

export async function verifyMapModes(page: Page, files: SyntheticFixtures) {
  // The table mode is always available and is the honest baseline.
  await page.getByRole('button', { name: '结果表', exact: true }).click()
  await expect(page.getByRole('region', { name: '分析结果表' }).locator('tbody tr')).toHaveCount(3)
  for (const [label, mode] of [['2D 地图', '2d'], ['3D 地球', '3d']] as const) {
    const button = page.getByRole('button', { name: label, exact: true })
    if (await button.isDisabled()) {
      await expect(page.getByRole('status').filter({ hasText: '无法使用 WebGL 2' })).toBeVisible()
      continue
    }
    await button.click()
    const state = await mapModeState(page, mode)
    if (state === 'ready') {
      await expect(page.locator(`.map-surface[data-map-renderer="${mode}"]`)).toHaveAttribute('data-map-ready', 'true')
    } else {
      await expect(page.getByRole('alert')).toContainText('未能渲染')
      await expect(page.locator('button[data-map-mode="table"]')).toHaveAttribute('aria-pressed', 'true')
    }
  }
  await page.getByRole('button', { name: '结果表', exact: true }).click()
  // The county picked on the chart is carried onto the map; its evidence opens in the UI.
  await expect(page.getByRole('region', { name: '所选区县' })).toHaveAttribute('data-selected-county', files.truth.rank_2020[0])
  await page.getByRole('region', { name: '所选区县' }).getByRole('button', { name: '查看来源证据', exact: true }).click()
  await expect(page.getByRole('region', { name: '来源证据' })).toContainText(files.sha('baseline_panel'))
}

export async function verifyChartUi(page: Page, files: SyntheticFixtures, runs: Research) {
  await selectHistory(page, runs.intensive)
  const charts = page.getByRole('region', { name: '固定运行的图表' })
  await charts.getByRole('button', { name: '排行', exact: true }).click()
  const ranking = charts.getByRole('figure', { name: /集约利用名次/ })
  // The PNG button enables only after a real canvas rendered; the twin table carries the verifiable numbers.
  await expect(ranking.locator('[data-action=chart-png]')).toBeEnabled()
  await ranking.getByText('图表表格视图', { exact: true }).click()
  const twin = ranking.getByRole('table', { name: '名次表格视图' })
  await expect(twin.locator('tbody tr')).toHaveCount(3)
  const top = twin.locator(`button[data-chart-region="${files.truth.rank_2020[0]}"]`)
  await expect(top.locator('xpath=ancestor::tr')).toContainText('1')
  await top.click()
  await expect(page.getByRole('region', { name: '分析结果表' }).locator(`button[data-region="${files.truth.rank_2020[0]}"]`))
    .toHaveAttribute('aria-pressed', 'true')
  // The chart toolbar carries the picked county onto the map page, modes and evidence included.
  await charts.getByRole('link', { name: '在专题地图打开当前选择', exact: true }).click()
  await expect(page).toHaveURL(/\/map\?/)
  await verifyMapModes(page, files)
  await page.goto('/analysis')
  await selectHistory(page, runs.association)
  const scatter = page.getByRole('region', { name: '固定运行的图表' }).getByRole('figure', { name: /散点/ })
  await expect(scatter.locator('[data-action=chart-png]')).toBeEnabled()
  await scatter.getByText('图表表格视图', { exact: true }).click()
  await expect(scatter.getByRole('table', { name: '散点表格视图' }).locator('tbody tr')).toHaveCount(3)
}
