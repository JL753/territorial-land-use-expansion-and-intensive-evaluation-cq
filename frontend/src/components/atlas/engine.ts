// The archived research renderer has a single lifetime. The Vue router owns its
// navigation, and no uploaded or server-provided data goes through its HTML templates.
export interface AtlasBridge {
  sync(params: URLSearchParams): void
  navigate(path: string): void
  setStyle(index: number): void
  logout(): void
  health(): Promise<string[]>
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
    .atlas-host{min-height:100dvh;color-scheme:light}
    .atlas-host .heroName{color:white}
    .atlas-host .tablebox,.atlas-host .wrap>*{max-width:100%}
    .studio .workspace-link{flex-shrink:0;color:var(--sea);padding:7px;border-radius:9px;background:var(--soft)}
    .studio .workspace-link span{font-size:14px}
    .studio .live-links{margin-bottom:14px;justify-content:space-between}
    .studio .live-links .btn{font-size:14px}
    @media(max-width:1250px){.studio .workspace-link span,.studio .searchBox kbd{display:none}}
    @media(max-width:920px){.studio .searchBox span{display:none}}
    @media(max-width:460px){.studio header .themes button{font-size:12px;padding-inline:4px}}
  `)
  return { engine: window.landAtlas, css: sheets.join('\n') }
}
export function loadAtlas() {
  return loading ??= load().catch(error => { loading = undefined; throw error })
}
