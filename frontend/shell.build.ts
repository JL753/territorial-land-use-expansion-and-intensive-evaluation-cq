import { createHash } from 'node:crypto'
import { readFileSync, readdirSync } from 'node:fs'
import { join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { transformWithOxc, type Plugin } from 'vite'

export const cesiumSections = ['Assets', 'Widgets', 'Workers', 'ThirdParty'] as const
const workerName = 'land-shell-worker.js'
const workerSource = fileURLToPath(new URL('./src/shell/worker.ts', import.meta.url))
const favicon = new URL('./public/favicon.svg', import.meta.url)
const appManifest = 'manifest.webmanifest'
const assetName = /^assets\/[A-Za-z0-9_.-]+-[A-Za-z0-9_-]{8,}\.[a-z0-9]+$/
const publicName = /^[A-Za-z0-9_-][A-Za-z0-9_.-]*$/

function cesiumFiles(root: string): string[] {
  // Read only the four package directories that the static-copy plugin publishes.
  return cesiumSections.flatMap((section) => {
    const source = join(root, section)
    return readdirSync(source, { recursive: true, withFileTypes: true })
      .filter((entry) => entry.isFile())
      .map((entry) => {
        const segments = relative(source, join(entry.parentPath, entry.name)).split(sep)
        if (!segments.every((segment) => publicName.test(segment))) throw new Error('Unexpected Cesium filename')
        return ['cesium', section, ...segments].join('/')
      })
  })
}

export function publicShell(cesiumRoot: string): Plugin {
  return {
    name: 'land-public-shell',
    apply: 'build',
    enforce: 'post',
    configResolved({ base }) {
      if (base !== '/') throw new Error('The production shell must be mounted at the origin root (base=/).')
    },
    transformIndexHtml: {
      order: 'pre',
      handler: () => [
        { tag: 'link', attrs: { rel: 'manifest', href: `/${appManifest}` }, injectTo: 'head' },
        { tag: 'script', attrs: { type: 'module', src: '/src/shell/register.ts' }, injectTo: 'body' },
      ],
    },
    generateBundle: {
      order: 'post',
      async handler(_options, bundle) {
        const index = bundle['index.html']
        if (index?.type !== 'asset') throw new Error('Missing public shell HTML')
        const hashed = Object.keys(bundle).filter((name) => name.startsWith('assets/'))
        if (!hashed.length || !hashed.every((name) => assetName.test(name))) {
          throw new Error('Only hashed public files may be emitted under assets/')
        }
        const publicFiles = ['favicon.svg', appManifest, 'templates/county-panel-template.csv', ...hashed].sort()
        const precache = ['/', ...publicFiles.map((file) => `/${file}`)]
        const inventory = JSON.stringify([...publicFiles, ...cesiumFiles(cesiumRoot)].sort())
        const manifest = JSON.stringify({
          id: '/', name: '国土空间数据研究平台', short_name: '县域研究', lang: 'zh-CN',
          start_url: '/', scope: '/', display: 'standalone',
          icons: [{ src: '/favicon.svg', type: 'image/svg+xml', sizes: 'any' }],
        })
        const { code } = await transformWithOxc(readFileSync(workerSource, 'utf8'), workerSource)
        const version = createHash('sha256').update(index.source).update(inventory).update(manifest)
          .update(readFileSync(favicon)).update(code).digest('hex').slice(0, 24)
        this.emitFile({ type: 'asset', fileName: appManifest, source: manifest })
        this.emitFile({ type: 'asset', fileName: 'shell-assets.json', source: inventory })
        this.emitFile({ type: 'asset', fileName: workerName, source: `const LAND_SHELL = ${JSON.stringify({
          cacheName: `land-shell-${version}`, precache,
        })};\n${code}` })
      },
    },
  }
}
