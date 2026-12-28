// The archived research renderer has a single lifetime. The Vue router owns its
// navigation, and no uploaded or server-provided data goes through its HTML templates.
export interface ArchiveNote {
  revision:number
  draft:string
  comments:{role:string; msg:string; done:boolean}[]
}
export interface AtlasBridge {
  explain(metric:number, year:number, weight:number, cloud:boolean):Promise<{text:string}>
  note(run:number, body?:ArchiveNote):Promise<ArchiveNote>
  features: readonly (readonly [string, string])[]
  sync(params: URLSearchParams): void
  navigate(path: string): void
  account(): void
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
  'vendor/fuse.min', 'vendor/echarts.min', 'copilot', 'nova', 'districts', 'studio']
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
    .atlas-host.studio:is(.night,.jade,.print){
      color-scheme:inherit;background:none;font-family:var(--font-body);
      --bg:var(--surface-page);--paper:var(--surface-card);--ink:var(--text-body);
      --mut:var(--text-muted);--edge:var(--line);--sea:var(--text-brand);
      --soft:var(--surface-selected);--wash:var(--surface-field);--shade:var(--shadow-card)
    }
    .atlas-host.studio #root{display:block;min-height:0}
    .atlas-host.studio .wrap{padding:0;max-width:none}
    .atlas-host.studio .tablebox,.atlas-host .wrap>*{max-width:100%}
    .atlas-host.studio .panel{border-radius:var(--radius-md)}
    .atlas-host.studio .tabs{align-items:center;flex-wrap:wrap;overflow:visible;gap:.4rem}
    .atlas-host.studio .tabs .field{margin-inline-start:auto;max-width:100%}
    .atlas-host.studio .import-links{
      display:flex;align-items:center;flex-wrap:wrap;gap:.5rem;
      padding:.8rem 1rem;margin-bottom:1.25rem;border-radius:var(--radius-md);
      border:1px solid var(--edge);background:var(--paper)
    }
    .import-links strong{margin-right:auto;font-size:.94rem}
    .atlas-host.studio .import-links button:first-of-type{background:var(--brand-500);color:var(--text-on-brand)}
    @container work (max-width:580px){
      .atlas-host.studio .tabs .field{margin-inline-start:0}
      .import-links strong{width:100%}
      .atlas-host.studio .import-links .btn{padding-inline:.52rem;font-size:.8rem}
    }
    .atlas-host.studio .tabs .on{color:var(--text-on-brand);background:var(--brand-500)}
    @container work (max-width:1010px){
      .studio .workspace{grid-template-columns:minmax(0,1fr)!important;height:auto}
      .studio .atlas{grid-row:1;min-height:440px}
      .studio .qaGrid{grid-template-columns:minmax(0,1fr)}
      .studio .tiles{grid-template-columns:repeat(2,minmax(0,1fr))}
    }
    @container work (max-width:650px){
      .studio .grid,.studio .tiles{grid-template-columns:minmax(0,1fr)}
    }
  `)
  return { engine: window.landAtlas, css: sheets.join('\n') }
}
export function loadAtlas() {
  return loading ??= load().catch(error => { loading = undefined; throw error })
}
