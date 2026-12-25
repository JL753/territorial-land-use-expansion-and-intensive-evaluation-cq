import { computed, readonly, ref } from 'vue'
import { defineStore } from 'pinia'

export const themes = [
  { id: 'mountain-mist', label: '实证研究室', dark: false },
  { id: 'forest', label: '山水图志', dark: false },
  { id: 'sakura', label: '樱语粉', dark: false },
  { id: 'midnight', label: '深夜琥珀', dark: true },
  { id: 'nebula', label: '星云紫', dark: true },
  { id: 'cyber', label: '星夜指挥台', dark: true },
] as const
export type ThemeId = (typeof themes)[number]['id']
const storageKey = 'land-observatory-theme-v1'
const defaultTheme = themes.find((item) => item.id === 'cyber')!

function findTheme(id: unknown) { return themes.find((item) => item.id === id) }
function savedTheme(): ThemeId {
  try { return findTheme(window.localStorage.getItem(storageKey))?.id ?? defaultTheme.id }
  catch { return defaultTheme.id }
}

export const useThemeStore = defineStore('theme', () => {
  const selected = ref<ThemeId>(savedTheme())
  const active = computed(() => findTheme(selected.value) ?? defaultTheme)

  function init() {
    if (typeof document === 'undefined') return
    document.documentElement.dataset.theme = active.value.id
    document.documentElement.classList.toggle('dark', active.value.dark)
  }

  function apply(id: string) {
    const next = findTheme(id)
    if (!next) return
    selected.value = next.id
    init()
    try { window.localStorage.setItem(storageKey, next.id) }
    catch { /* Theme still works for this visit. */ }
  }

  return { selected: readonly(selected), active, init, apply }
})
