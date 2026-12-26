import { expect, test, type Page } from '@playwright/test'
import type { AxeResults } from 'axe-core'
import { createRequire } from 'node:module'
import { loginAt } from './fixtures'

const require = createRequire(import.meta.url)
const axePath = require.resolve('axe-core/axe.min.js')
const routes = [
  ['/', '研究总览', 'overview'], ['/map', '三维空间', 'map'], ['/analysis', '分析实验室', 'analysis'],
  ['/data', '数据中心', 'data'], ['/assistant', 'AI 研究助手', 'assistant'], ['/reports', '报告中心', 'reports'],
] as const
const viewports = [{ width: 1366, height: 768 }, { width: 1024, height: 768 }, { width: 390, height: 844 }]

test.use({ reducedMotion: 'reduce' })

async function scan(page: Page) {
  await page.addScriptTag({ path: axePath })
  const result = await page.evaluate(async () => {
    const axe = (window as Window & { axe?: typeof import('axe-core') }).axe
    if (!axe) throw new Error('axe-core was not loaded')
    return axe.run({ runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] } })
  }) as AxeResults
  expect(result.violations.map(({ id, nodes }) => ({ id, targets: nodes.map(({ target, failureSummary }) => ({ target, failureSummary })) }))).toEqual([])
}

for (const viewport of viewports) {
  test(`工作区六页布局与 WCAG 2.1 AA 自动扫描 · ${viewport.width}×${viewport.height}`, async ({ page }, info) => {
    await page.setViewportSize(viewport)
    await loginAt(page, '/')
    for (const [route, title, label] of routes) {
      await test.step(title, async () => {
        await page.goto(route === '/' ? '/?source=live' : route)
        await expect(page.getByRole('heading', { name: title, exact: true, level: 1 })).toBeVisible()
        await expect(page.locator('.workspace-snapshot')).toHaveText(/^快照 #\d+$/)
        const nav = page.getByRole('navigation', { name: '工作区', exact: true })
        if (viewport.width >= 1024) {
          await expect(nav.getByRole('link', { name: route==='/map'?'空间探索':route==='/analysis'?'研究分析':title, exact: true })).toHaveAttribute('aria-current', 'page')
        } else {
          await expect(nav).toHaveCount(0)
          await expect(page.getByRole('button', { name: '打开研究导航' })).toBeVisible()
        }
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1)
        const path = info.outputPath(`${label}-${viewport.width}.png`)
        await page.screenshot({ path, animations: 'disabled' })
        await info.attach(`${label}-${viewport.width}`, { path, contentType: 'image/png' })
        await scan(page)
      })
    }
  })
}

test('移动导航可键盘操作且选中的主题重载后恢复', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await loginAt(page, '/')
  await page.goto('/?source=live')
  const menu = page.getByRole('button', { name: '打开研究导航' })
  const dialog = page.getByRole('dialog', { name: '研究导航' })
  await menu.press('Enter')
  await expect(dialog.getByRole('button', { name: '关闭研究导航' })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(dialog.locator(':focus')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(menu).toBeFocused()
  await menu.press('Enter')
  await dialog.getByRole('link', { name: '报告中心' }).press('Enter')
  await expect(page).toHaveURL(/\/reports$/)
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('main')).toBeFocused()
  const selector = page.getByLabel('工作区主题')
  for (const id of ['forest', 'sakura', 'midnight', 'nebula', 'cyber', 'mountain-mist', 'midnight']) {
    await selector.selectOption(id)
    await expect(page.locator('html')).toHaveAttribute('data-theme', id)
  }
  await page.reload()
  await expect(selector).toHaveValue('midnight')
  await expect(page.locator('html')).toHaveClass(/\bdark\b/)
  await scan(page)
})


test('数据中心栏目深链接、URL 状态和数据源入口保持一致', async ({ page }) => {
  await loginAt(page, '/data')
  await page.goto('/data?section=sources')
  await expect(page.getByRole('heading', { name: '数据源检索目录', exact: true })).toBeVisible()
  await expect(page.locator('a[target="_blank"]')).toHaveCount(8)
  await page.getByRole('link', { name: /返回导入与任务/ }).click()
  await expect(page).toHaveURL((url) => url.pathname === '/data' && !url.searchParams.has('section'))
  await page.getByRole('button', { name: /数据源/ }).click()
  await expect(page).toHaveURL((url) => url.pathname === '/data' && url.searchParams.get('section') === 'sources')
  await page.getByRole('button', { name: /资料目录/ }).click()
  await expect(page).toHaveURL((url) => url.pathname === '/data' && url.searchParams.get('section') === 'catalog')
  await expect(page.getByRole('heading', { name: '标准资料与原件' })).toBeVisible()
})
