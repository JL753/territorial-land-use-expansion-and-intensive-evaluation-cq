import { computed, inject, provide, ref, watch, type InjectionKey } from 'vue'
import { useRoute, useRouter, type LocationQueryRaw } from 'vue-router'
import { useThemeStore, type ThemeId } from '../../stores/theme'
import { defaultPage, sectionOf, utilityOf, workspaceNavigation, type Section } from './navigation'

const styles = { night:'cyber', jade:'forest', paper:'mountain-mist', sakura:'sakura', midnight:'midnight', nebula:'nebula' } as const
const sharedKeys = ['county','year','metric','weight','run','view'] as const

// Scoped to the authenticated frame. Never project a fixed run id onto the live database.
function createWorkspace() {
  const route = useRoute()
  const router = useRouter()
  const theme = useThemeStore()
  const archive = computed(() => route.query.source === 'archive' ||
    (route.meta.defaultArchive === true && route.query.source !== 'live'))
  const path = computed(() => workspaceNavigation.find(item=>item.path===route.path)?.path ?? '/')
  const page = computed(() => {
    const n = Number(route.query.page)
    if (!Number.isInteger(n) || n < 0 || n > 34 || !archive.value) return defaultPage[path.value]
    return path.value === '/' || sectionOf(n) === path.value ? n : defaultPage[path.value]
  })
  const section = computed(() => archive.value ? sectionOf(page.value) : path.value)
  const utility = computed(() => archive.value ? utilityOf(page.value) : undefined)
  const memory = ref<Partial<Record<Section,string>>>({})
  const previous = ref<Partial<Record<Section,LocationQueryRaw>>>({})
  const atlasFocus = ref<LocationQueryRaw>({})
  const account = ref(false)
  const lastScope = ref(true)
  const usingAtlas = computed(() => utility.value ? lastScope.value : archive.value)
  const style = computed(() => Object.keys(styles).find(k => styles[k as keyof typeof styles] === theme.selected) ?? 'night')
  watch(() => route.fullPath, () => {
    if (route.meta.public || !route.matched.length) return
    if (typeof route.query.style === 'string' && Object.hasOwn(styles,route.query.style)) {
      const preset = styles[route.query.style as keyof typeof styles]
      if (theme.selected !== preset) theme.apply(preset)
    }
    if (utility.value) return
    lastScope.value = archive.value
    if (archive.value) {
      const focus: LocationQueryRaw = {}
      for (const key of sharedKeys) {
        const value = route.query[key]
        if (typeof value === 'string') focus[key] = value
      }
      atlasFocus.value = focus
      previous.value[section.value] = { ...route.query, page:String(page.value) }
    } else {
      memory.value[section.value] = route.fullPath
    }
  }, { immediate:true })
  function atlasLink(n:number, extra:LocationQueryRaw={}) {
    return router.resolve({ path:sectionOf(n), query:{...atlasFocus.value, ...extra, source:'archive', page:String(n), style:style.value} }).fullPath
  }
  function link(key:Section, fixed=usingAtlas.value) {
    if (!fixed) {
      const back = memory.value[key]
      if (back) {
        const resolved = router.resolve(back)
        return router.resolve({path:resolved.path,query:{...resolved.query,style:undefined},hash:resolved.hash}).fullPath
      }
      return key === '/' && router.resolve('/').meta.defaultArchive ? '/?source=live' : key
    }
    const saved = previous.value[key]
    if (saved && (key===section.value || !archive.value || utility.value)) {
      return atlasLink(Number(saved.page), saved)
    }
    return atlasLink(defaultPage[key])
  }
  function applyTheme(id:ThemeId) {
    theme.apply(id)
    if (archive.value || route.query.style) {
      void router.replace({query:{...route.query,style:style.value},hash:route.hash})
    }
  }
  return { archive, usingAtlas, section, page, utility, account, link, atlasLink, applyTheme, style }
}

const workspaceKey: InjectionKey<ReturnType<typeof createWorkspace>> = Symbol('workspace')
export function provideWorkspace() {
  const workspace = createWorkspace()
  provide(workspaceKey,workspace)
  return workspace
}
export function useWorkspace() {
  const workspace = inject(workspaceKey)
  if (!workspace) throw new Error('缺少工作区上下文')
  return workspace
}
