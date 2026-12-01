import { defineConfig } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const { LAND_E2E_BASE_URL: baseURL, LAND_E2E_ROOT: root, LAND_E2E_RUN_ID: run,
  LAND_E2E_REPORT_DIR: reports, LAND_E2E_BROWSER_CHANNEL: channel } = process.env
if (!baseURL || !/^http:\/\/127\.0\.0\.1:\d{4,5}$/.test(baseURL) || !root || !run || !reports ||
  readFileSync(join(root, '.land-e2e'), 'ascii') !== run) {
  throw new Error('Use node e2e/run.mjs (npm run test:e2e) to start the isolated Playwright services')
}
if (channel && channel !== 'chrome' && channel !== 'msedge' && channel !== 'chromium') {
  throw new Error('LAND_E2E_BROWSER_CHANNEL must be chrome, msedge, or chromium')
}

export default defineConfig({
  testDir: './e2e',
  testIgnore: process.env.LAND_E2E_PRODUCTION === '1' ? [] : ['**/offline.spec.ts'],
  // A runner owns one disposable catalog; library mutations must never overlap.
  workers: 1,
  retries: 0,
  forbidOnly: !!process.env.CI,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  outputDir: join(reports, 'artifacts'),
  reporter: [['list'], ['json', { outputFile: join(reports, 'results.json') }]],
  use: {
    baseURL,
    browserName: 'chromium',
    channel: channel || undefined,
    viewport: { width: 1366, height: 768 },
    headless: true,
    actionTimeout: 15_000,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    launchOptions: process.env.LAND_E2E_SOFTWARE_WEBGL === '1'
      ? { args: ['--enable-webgl', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }
      : undefined,
  },
})
