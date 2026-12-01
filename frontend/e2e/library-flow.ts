import { expect, type Page } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { basename } from 'node:path'
import type { Batch, BatchTicket, BoundaryItem, CatalogPage, ConflictPage, ImportManifest, Original,
  PanelItem, RasterItem, Snapshot } from '../src/api/library'
import type { UploadStatus } from '../src/api/uploadFile'
import { A, LIB, csrf, digest, json, post, responseFrom, type SyntheticFixtures } from './fixtures'

export const fileInput = (page: Page) => page.getByLabel('选择统计表、边界、分类栅格（可多选）', { exact: true })
const submit = (page: Page) => page.getByRole('button', { name: /^按声明提交合并/ })
export const head = async (page: Page) => json<Snapshot>(await page.request.get(`${LIB}/current`))
export const showHead = (page: Page, snapshot: Snapshot) => expect(page.getByText(`快照 #${snapshot.snapshot_id} · 修订 ${snapshot.revision}`, { exact: true })).toBeVisible()

export async function waitBatch(page: Page, id: number, status: Batch['status'] = 'succeeded') {
  const read = async () => json<Batch>(await page.request.get(`${LIB}/imports/${id}`))
  await expect.poll(async () => (await read()).status, { message: `batch #${id} must finish` })
    .toMatch(/^(succeeded|failed|rejected)$/)
  const detail = await read()
  expect(detail.status, JSON.stringify({ summary: detail.summary, issues: detail.issues })).toBe(status)
  return detail
}

export async function startUpload(page: Page, path: string) {
  const bytes = readFileSync(path)
  const upload = await post<UploadStatus>(page, `${LIB}/uploads`, { filename: basename(path), byte_size: bytes.length }, 200)
  expect(upload.received).toEqual([])
  return { bytes, upload }
}

async function put(page: Page, upload: UploadStatus, bytes: Buffer, index: number, headers: Record<string, string>) {
  const chunk = bytes.subarray(index * upload.part_size, (index + 1) * upload.part_size)
  const response = await page.request.put(`${LIB}/uploads/${upload.upload_id}/parts/${index}`, {
    data: chunk, headers: { ...headers, 'Content-Type': 'application/octet-stream', 'X-Chunk-SHA256': digest(chunk) },
  })
  expect(response.status()).toBe(204)
}

export async function apiUpload(page: Page, path: string) {
  const { upload, bytes } = await startUpload(page, path)
  const headers = await csrf(page)
  for (let i = 0; i < Math.ceil(bytes.length / upload.part_size); i++) await put(page, upload, bytes, i, headers)
  const completed = await post<UploadStatus>(page, `${LIB}/uploads/${upload.upload_id}/complete`, undefined, 200)
  expect(completed.asset_sha256).toBe(digest(bytes))
  return completed
}

async function resumePanel(page: Page, path: string) {
  // Simulate a transfer interrupted after one part, and an identical retry of that part.
  const { upload, bytes } = await startUpload(page, path)
  expect(bytes.length).toBeGreaterThan(upload.part_size)
  const headers = await csrf(page)
  await put(page, upload, bytes, 0, headers)
  await put(page, upload, bytes, 0, headers)
  const base = `${LIB}/uploads/${upload.upload_id}`
  const status = await json<UploadStatus>(await page.request.get(base))
  expect(status).toMatchObject({ status: 'open', received: [{ index: 0, sha256: digest(bytes.subarray(0, upload.part_size)) }] })
  const sent: string[] = []
  const log = (request: import('@playwright/test').Request) => {
    const path = new URL(request.url()).pathname
    if (request.method() === 'PUT' && path.startsWith(`${base}/parts/`)) sent.push(path)
  }
  page.on('request', log)
  try {
    await page.getByLabel('续传 / 已归档上传编号', { exact: true }).fill(upload.upload_id)
    const [response] = await Promise.all([responseFrom(page, 'POST', `${base}/complete`), fileInput(page).setInputFiles(path)])
    expect(await json<UploadStatus>(response)).toMatchObject({ status: 'complete', asset_sha256: digest(bytes) })
  } finally { page.off('request', log) }
  expect(sent).toEqual(Array.from({ length: Math.ceil(bytes.length / upload.part_size) - 1 }, (_, i) => `${base}/parts/${i + 1}`))
}

export const draft = (page: Page, filename: string) => page.locator('details.asset-card').filter({
  has: page.locator('summary').filter({ hasText: filename }),
})

export async function openDraft(item: ReturnType<typeof draft>) {
  await expect(item).toBeVisible()
  if (await item.getAttribute('open') === null) await item.locator('summary').click()
  return item
}

async function declareRaster(page: Page, files: SyntheticFixtures, year: 2015 | 2020 | 2022) {
  const item = await openDraft(draft(page, basename(files.path(`raster_${year}`))))
  await item.getByLabel('产品名称', { exact: true }).fill(files.classification.product)
  await item.getByLabel('栅格年份', { exact: true }).fill(String(year))
  await item.getByLabel('不透水 / 建设用地代理类别', { exact: true }).fill(String(files.classification.built_class))
  await item.getByLabel('分类字典（每行一条“编码=名称”）', { exact: true })
    .fill(Object.entries(files.classification.classes).map(([code, label]) => `${code}=${label}`).join('\n'))
}

export async function queueUi(page: Page, action: () => Promise<void> = () => submit(page).click(), status: Batch['status'] = 'succeeded') {
  const [response] = await Promise.all([responseFrom(page, 'POST', `${LIB}/imports`), action()])
  const ticket = await json<BatchTicket>(response, 202)
  const manifest = response.request().postDataJSON() as ImportManifest
  const batch = await waitBatch(page, ticket.batch_id, status)
  await expect(page.getByRole('heading', { name: `导入批次 #${batch.batch_id}`, exact: true })).toBeVisible()
  await expect(page.getByRole('article', { name: `导入批次 #${batch.batch_id}`, exact: true })
    .getByRole('status')).toHaveText(status === 'succeeded' ? '处理完成' : '失败')
  return { batch, manifest, ticket }
}

export async function importBaseline(page: Page, files: SyntheticFixtures) {
  await queueUi(page, () => fileInput(page).setInputFiles(files.path('boundary')))
  await showHead(page, await head(page))
  const boundaries = await json<CatalogPage<BoundaryItem>>(await page.request.get(`${LIB}/catalog?kind=boundary`))
  expect(boundaries.count).toBe(1)
  const boundary = boundaries.results[0]
  expect(boundary).toMatchObject({ county_count: 3, label: files.boundary.edition_label })
  await fileInput(page).setInputFiles([files.path('raster_2015'), files.path('raster_2020')])
  await expect(draft(page, basename(files.path('raster_2020')))).toBeVisible()
  await expect(fileInput(page)).toBeEnabled()
  await resumePanel(page, files.path('baseline_panel'))
  await declareRaster(page, files, 2015)
  await declareRaster(page, files, 2020)
  const panel = await openDraft(draft(page, basename(files.path('baseline_panel'))))
  await panel.getByLabel('统计面板的区划版', { exact: true }).selectOption(String(boundary.edition_id))
  const { batch, manifest } = await queueUi(page)
  expect(manifest.upload_ids).toHaveLength(3)
  expect(batch.summary).toMatchObject({ conflicts: 0, pending: 0 })
  const baseline = await head(page)
  expect(baseline.snapshot_id).toBe(batch.result_snapshot_id)
  await assertCoverage(page, [2015, 2020], files.truth.facts_per_year)
  return { baseline, edition: boundary.edition_id }
}

export async function assertCoverage(page: Page, years: number[], facts: number) {
  const panels = await json<CatalogPage<PanelItem>>(await page.request.get(`${LIB}/catalog?kind=panel`))
  expect(panels.count).toBe(years.length * facts)
  expect(panels.coverage.years).toEqual(years)
  const rasters = await json<CatalogPage<RasterItem>>(await page.request.get(`${LIB}/catalog?kind=raster`))
  expect(rasters.results.map((item) => item.year)).toEqual(years)
}

export async function importMixed(page: Page, files: SyntheticFixtures, edition: number) {
  await fileInput(page).setInputFiles([files.path('append_panel'), files.path('equal_panel'), files.path('conflict_panel'), files.path('raster_2022')])
  const copies = draft(page, basename(files.path('append_panel')))
  await expect(copies).toHaveCount(2)
  for (const item of [copies.nth(0), copies.nth(1), draft(page, basename(files.path('equal_panel')))]) {
    await openDraft(item)
    await item.getByLabel('统计面板的区划版', { exact: true }).selectOption(String(edition))
  }
  await declareRaster(page, files, 2022)
  const submission = await queueUi(page)
  expect(submission.manifest.upload_ids).toHaveLength(4)
  expect(submission.batch.summary).toMatchObject({ conflicts: 1 })
  await assertCoverage(page, [2015, 2020, 2022], files.truth.facts_per_year)
  const y2020 = await json<CatalogPage<PanelItem>>(await page.request.get(`${LIB}/catalog?kind=panel&year=2020`))
  const fact = y2020.results.find((row) => row.region_code === A && row.indicator_key === 'gdp')
  expect(fact).toMatchObject({ value: files.truth.gdp_a_2020.value, unit: files.truth.gdp_a_2020.unit,
    definition: { price_basis: 'constant', price_base_year: 2020, scope: 'whole_region' } })
  expect(fact?.evidence.map((source) => source.asset_sha256).sort()).toEqual([files.sha('baseline_panel'), files.sha('equal_panel')].sort())
  expect(fact?.evidence).toEqual(expect.arrayContaining([expect.objectContaining({ raw_text: '12', raw_unit: '亿元',
    conversion: '亿元×10000→万元', location: expect.objectContaining({ row: expect.any(Number), column: expect.any(Number) }) })]))
  const conflicts = await json<ConflictPage>(await page.request.get(`${LIB}/conflicts`))
  expect(conflicts.count).toBe(1)
  expect(conflicts.results[0]).toMatchObject({ region_code: A, year: 2020, current: { value_text: '120000' },
    candidates: [expect.objectContaining({ value_text: '130000' })], applicable: true })
  const originals = await json<{ results: Original[] }>(await page.request.get(`${LIB}/assets`))
  const sameName = originals.results.filter((item) => item.filename === basename(files.path('append_panel')))
  expect(sameName.map((item) => item.sha256).sort()).toEqual([files.sha('append_panel'), files.sha('conflict_panel')].sort())
  for (const entry of sameName) {
    const response = await page.request.get(`${LIB}/assets/${entry.sha256}/download`)
    expect(response.status()).toBe(200)
    expect(digest(await response.body())).toBe(entry.sha256)
  }
  return submission
}

export async function verifyDuplicate(page: Page, files: SyntheticFixtures, original: Awaited<ReturnType<typeof importMixed>>) {
  const before = await head(page)
  expect(await post<BatchTicket>(page, `${LIB}/imports`, original.manifest)).toEqual(original.ticket)
  const replacement = await apiUpload(page, files.path('append_panel'))
  const statuses = await Promise.all(original.manifest.upload_ids.map(async (id) => json<UploadStatus>(await page.request.get(`${LIB}/uploads/${id}`))))
  const oldId = statuses.find((item) => item.asset_sha256 === replacement.asset_sha256)?.upload_id
  expect(oldId).toBeTruthy()
  const declarations = { ...original.manifest.declarations }
  declarations[replacement.upload_id] = declarations[oldId!]
  delete declarations[oldId!]
  const replay = await post<BatchTicket>(page, `${LIB}/imports`, { ...original.manifest, declarations, request_id: randomUUID(),
    upload_ids: original.manifest.upload_ids.map((id) => id === oldId ? replacement.upload_id : id), expected_revision: before.revision })
  expect(replay).toEqual(original.ticket)
  expect(await head(page)).toEqual(before)
  await assertCoverage(page, [2015, 2020, 2022], files.truth.facts_per_year)
}
