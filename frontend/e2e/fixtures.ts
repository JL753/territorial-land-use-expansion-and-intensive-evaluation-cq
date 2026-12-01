import { expect, type APIResponse, type Page } from '@playwright/test'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

export function required(name: string): string {
  const value = process.env[name]
  if (!value) throw new Error(`${name} must be set by the isolated E2E runner`)
  return value
}

export const credentials = {
  get username() { return required('LAND_E2E_USERNAME') },
  get password() { return required('LAND_E2E_PASSWORD') },
}

export async function loginAt(page: Page, target: '/data' | '/map' | '/analysis' | '/assistant' | '/' = '/data') {
  await page.goto(target)
  await expect(page).toHaveURL((url) => url.pathname === '/login' && url.searchParams.get('next') === target)
  await page.getByLabel('用户名', { exact: true }).fill(credentials.username)
  await page.getByLabel('密码', { exact: true }).fill(credentials.password)
  await page.getByRole('button', { name: '进入工作区', exact: true }).click()
  await expect(page).toHaveURL((url) => url.pathname === target && url.search === '')
}

export async function relogin(page: Page, target: '/data' | '/map' | '/analysis' | '/assistant' | '/' = '/analysis') {
  await page.getByRole('button', { name: '退出登录', exact: true }).click()
  await expect(page).toHaveURL(/\/login$/)
  await loginAt(page, target)
}

type Response = Pick<APIResponse, 'status' | 'url' | 'text' | 'json'>

export async function json<T>(response: Response, status = 200): Promise<T> {
  if (response.status() !== status) {
    const body = await response.text()
    expect(response.status(), `${new URL(response.url()).pathname}: ${body.slice(0, 900)}`).toBe(status)
  }
  return (await response.json()) as T
}

export type FixtureKey = 'boundary' | 'baseline_panel' | 'append_panel' | 'equal_panel' | 'conflict_panel' | 'bad_panel'
  | 'raster_2015' | 'raster_2020' | 'raster_2022' | 'raster_missing_2020'
interface ExpansionTruth {
  common_pixels: number; initial_built: number; final_built: number; gains: number; losses: number; net_km2: number
}
interface Manifest {
  label: string; files: Record<FixtureKey, string>; years: number[]; counties: Record<string, string>
  boundary: { edition_label: string; vintage: string }
  classification: { product: string; built_class: number; classes: Record<string, string> }
  truth: {
    expansion: Record<string, ExpansionTruth>; rank_2020: string[]; scores_2020: Record<string, number>
    association: { n: number; rho: number; interpretation: string }
    gdp_a_2020: { value: string; unit: string; conflict: string }
    partial_a_2020: { owned: number; valid: number; coverage: number }
    facts_per_year: number; pixel_area_km2: number
  }
}

export function syntheticFixtures() {
  const root = required('LAND_E2E_FIXTURES')
  const manifest = JSON.parse(readFileSync(join(root, 'manifest.json'), 'utf8')) as Manifest
  if (!manifest.label.startsWith('合成')) throw new Error('Acceptance requires a generated synthetic fixture manifest')
  const path = (key: FixtureKey) => join(root, manifest.files[key])
  return { ...manifest, path, sha: (key: FixtureKey) => digest(readFileSync(path(key))) }
}
export type SyntheticFixtures = ReturnType<typeof syntheticFixtures>
export const A = '990101'
export const API = '/api/v1'
export const LIB = `${API}/library`
export const RUNS = `${API}/analysis/runs`
export const AGENT = `${API}/agent`
export const FAILURE_QUESTION = '合成验收：模拟本地模型失联'
export const SUCCESS_ANSWER = '合成验收：已查到固定分析运行的排名，请核对结果和引文。'

export async function csrf(page: Page): Promise<Record<string, string>> {
  const session = await json<{ authenticated: boolean; csrf_token: string }>(await page.request.get(`${API}/auth/session`))
  expect(session.authenticated).toBe(true)
  return { 'X-CSRFToken': session.csrf_token }
}

export const digest = (bytes: Buffer) => createHash('sha256').update(bytes).digest('hex')

export function responseFrom(page: Page, method: string, pathname: string) {
  return page.waitForResponse((response) => response.request().method() === method &&
    new URL(response.url()).pathname === pathname)
}

export async function post<T>(page: Page, path: string, data?: object, status = 202): Promise<T> {
  return json<T>(await page.request.post(path, { data, headers: await csrf(page) }), status)
}
