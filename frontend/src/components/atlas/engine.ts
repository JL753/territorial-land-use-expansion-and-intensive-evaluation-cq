// The archived research renderer has a single lifetime. The Vue router owns its
// navigation, and no uploaded or server-provided data goes through its HTML templates.
export interface AtlasBridge {
  sync(params: URLSearchParams): void
  navigate(path: string): void
  setStyle(index: number): void
}
interface AtlasEngine {
  mount(root: ShadowRoot, bridge: AtlasBridge): void
  show(query: string, palette: number): void
  search(): void
  credits(): void
  dispose(): void
}
declare global {
  interface Window { landAtlas?: AtlasEngine }
}
const scripts = ['data', 'icons', 'three', 'terrain', 'catalog', 'zip', 'app', 'atlas', 'vendor/bayes',
  'vendor/fuse.min', 'vendor/echarts.min', 'copilot', 'nova', 'studio']
const loaded = new Set<string>()
let loading: Promise<{ engine: AtlasEngine; css: string }> | undefined

async function load() {
  const sheets = await Promise.all(['style', 'studio', 'atlas', 'nova'].map(async name => {
    const response = await fetch('/atlas/' + name + '.css', { credentials: 'same-origin' })
    if (!response.ok || !response.headers.get('content-type')?.startsWith('text/css')) {
      throw new Error('研究图集样式无法读取，请检查会话和构建版本。')
    }
    return (await response.text()).replace(/\bbody\b/g, '.atlas-host')
      .replace(/url\(([a-z]+\.(?:svg|png|jpg))\)/g, 'url(/atlas/$1)')
      .replace(/\.panorama h1/g, '.panorama .heroName')
  }))
  for (const file of scripts) {
    if (loaded.has(file)) continue
    await new Promise<void>((resolve, reject) => {
      const el = document.createElement('script')
      el.src = '/atlas/' + file + '.js'
      el.onload = () => { loaded.add(file); resolve() }
      el.onerror = () => { el.remove(); reject(new Error('图集组件未载入，请重新登录或刷新页面。')) }
      document.head.appendChild(el)
    })
  }
  if (!window.landAtlas) throw new Error('研究图集版本不一致，请重新构建前端。')
  sheets.push(`
    :host{display:block;min-width:0;max-width:100%}
    .atlas-host.studio{background:none}
    .atlas-host.studio #root{display:block!important;min-height:auto}
    .atlas-host.studio .wrap{padding:0;max-width:none}
    .atlas-host .heroName{color:white}
    .atlas-host .spatial{min-width:0}
    .atlas-host .tablebox, .atlas-host .wrap>*{max-width:100%}
    @container archive (max-width:1060px){
      .studio .workspace{grid-template-columns:minmax(0,1fr)!important}
      .studio .atlas{grid-row:1;min-height:440px}
      .studio .tiles{grid-template-columns:repeat(2,minmax(0,1fr))}
      .studio .qaGrid{grid-template-columns:minmax(0,1fr)}
    }
    @container archive (max-width:760px){
      .studio .grid,.studio .qaGrid,.studio .tiles{grid-template-columns:minmax(0,1fr)}
    }
  `)
  return { engine: window.landAtlas, css: sheets.join('\n') }
}
export function loadAtlas() {
  return loading ??= load().catch(error => { loading = undefined; throw error })
}
