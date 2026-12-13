<script setup lang="ts">
import { computed, nextTick, onMounted, onScopeDispose, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import UiDialog from '../ui/UiDialog.vue'
import { workspaceNavigation } from './navigation'

const router = useRouter()
const route = useRoute()
const open = ref(false)
const query = ref('')
const activeIndex = ref(0)
const trigger = ref<HTMLButtonElement>()
const searchInput = ref<HTMLInputElement>()

const commands = computed(() => workspaceNavigation.map((item) => ({
  ...item,
  id: `workspace-command-${item.path === '/' ? 'home' : item.path.slice(1)}`,
  searchText: `${item.title} ${item.description} ${item.keywords}`.toLocaleLowerCase(),
})))
const filtered = computed(() => {
  const term = query.value.trim().toLocaleLowerCase()
  return term ? commands.value.filter((item) => item.searchText.includes(term)) : commands.value
})

watch(query, () => { activeIndex.value = 0 })
watch(open, async (visible) => {
  await nextTick()
  if (visible) searchInput.value?.focus()
  else trigger.value?.focus()
})
watch(() => route.fullPath, () => {
  if (open.value) open.value = false
})

function show() {
  query.value = ''
  activeIndex.value = 0
  open.value = true
}

function choose(path: string) {
  open.value = false
  query.value = ''
  void router.push(path)
}

function moveActive(delta: number) {
  if (!filtered.value.length) return
  activeIndex.value = (activeIndex.value + delta + filtered.value.length) % filtered.value.length
}

function onSearchKeydown(event: KeyboardEvent) {
  if (event.isComposing) return
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    moveActive(1)
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    moveActive(-1)
  } else if (event.key === 'Enter') {
    event.preventDefault()
    const selected = filtered.value[activeIndex.value]
    if (selected) choose(selected.path)
  }
}

function onGlobalKeydown(event: KeyboardEvent) {
  if (event.isComposing || event.defaultPrevented) return
  if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    if (open.value) open.value = false
    else show()
    return
  }
  if (open.value || !event.altKey || event.ctrlKey || event.metaKey) return

  const target = event.target
  const editing = target instanceof HTMLElement && (
    target.isContentEditable || Boolean(target.closest('input, textarea, select, [contenteditable="true"]'))
  )
  if (editing) return

  const shortcut = Number(event.key)
  if (Number.isInteger(shortcut) && shortcut >= 1 && shortcut <= workspaceNavigation.length) {
    const item = workspaceNavigation[shortcut - 1]
    if (item) {
      event.preventDefault()
      void router.push(item.path)
    }
  }
}

onMounted(() => window.addEventListener('keydown', onGlobalKeydown))
onScopeDispose(() => window.removeEventListener('keydown', onGlobalKeydown))
</script>

<template>
  <div class="workspace-command">
    <button
      ref="trigger"
      class="command-trigger"
      type="button"
      data-action="command-palette"
      aria-haspopup="dialog"
      aria-keyshortcuts="Control+K Meta+K"
      @click="show"
    >
      <span class="command-trigger-icon" aria-hidden="true">⌕</span>
      <span>快速定位</span>
      <kbd>Ctrl K</kbd>
    </button>

    <UiDialog v-model="open" title="快速定位" class="command-dialog">
      <div class="command-dialog-body">
        <label class="command-search">
          <span aria-hidden="true">⌕</span>
          <input
            ref="searchInput"
            v-model="query"
            data-command-search
            type="search"
            role="combobox"
            aria-label="搜索页面与研究功能"
            aria-autocomplete="list"
            aria-controls="workspace-command-results"
            :aria-expanded="open"
            :aria-activedescendant="filtered[activeIndex]?.id"
            placeholder="搜索地图、扩张分析、资料导入、AI 助手…"
            autocomplete="off"
            @keydown="onSearchKeydown"
          >
          <kbd>ESC</kbd>
        </label>

        <p class="command-caption">页面与研究模块</p>
        <ul id="workspace-command-results" class="command-list" role="listbox" aria-label="搜索结果">
          <li v-for="(item, index) in filtered" :key="item.path" role="presentation">
            <button
              :id="item.id"
              type="button"
              role="option"
              tabindex="-1"
              :aria-selected="activeIndex === index"
              :class="{ active: activeIndex === index }"
              @mouseenter="activeIndex = index"
              @click="choose(item.path)"
            >
              <span class="command-symbol" aria-hidden="true">{{ item.symbol }}</span>
              <span class="command-copy">
                <strong>{{ item.title }}</strong>
                <small>{{ item.description }}</small>
              </span>
              <kbd>↵</kbd>
            </button>
          </li>
          <li v-if="!filtered.length" class="command-empty" role="status">
            没有找到匹配页面。试试“地图”“数据”“扩张”“AI”或“报告”。
          </li>
        </ul>

        <footer class="command-footer">
          <span><kbd>↑</kbd><kbd>↓</kbd> 选择</span>
          <span><kbd>Enter</kbd> 打开</span>
          <span><kbd>Esc</kbd> 关闭</span>
          <span class="command-page-shortcuts">页面快捷键：<kbd>Alt 1–6</kbd></span>
        </footer>
      </div>
    </UiDialog>
  </div>
</template>

<style scoped>
.workspace-command { display: inline-flex; min-width: 0; }
.command-trigger {
  display: inline-flex;
  align-items: center;
  gap: .48rem;
  min-height: 2.15rem;
  padding: .38rem .62rem;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  color: var(--text-muted);
  background: var(--surface-field);
  cursor: pointer;
  font: 600 .8rem/1.2 var(--font-body);
  transition: border-color var(--motion-fast), color var(--motion-fast), background var(--motion-fast);
}
.command-trigger:hover { color: var(--text-heading); border-color: var(--brand-500); background: var(--surface-selected); }
.command-trigger-icon { color: var(--text-brand); font-size: 1.1rem; line-height: 1; }
.command-trigger kbd, .command-search kbd, .command-list kbd, .command-footer kbd {
  border: 1px solid var(--line);
  border-radius: 5px;
  padding: .12rem .32rem;
  color: var(--text-muted);
  background: var(--surface-card);
  font: 600 .68rem/1.4 var(--font-mono);
  white-space: nowrap;
}
:deep(.command-dialog) {
  width: min(42rem, calc(100% - 1.5rem));
  max-height: min(78dvh, 42rem);
  margin: 9vh auto auto;
  padding: clamp(.8rem, 2vw, 1.2rem);
}
.command-dialog-body { display: grid; gap: .65rem; min-width: 0; }
.command-search {
  display: flex;
  align-items: center;
  gap: .6rem;
  min-height: 3rem;
  padding: .35rem .7rem;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  color: var(--text-brand);
  background: var(--surface-field);
}
.command-search:focus-within { outline: 2px solid var(--focus-ring); outline-offset: 2px; border-color: var(--brand-500); }
.command-search > span { font-size: 1.25rem; }
.command-search input {
  flex: 1;
  min-width: 0;
  border: 0;
  outline: 0;
  color: var(--text-heading);
  background: transparent;
  font: 500 .9rem/1.4 var(--font-body);
}
.command-search input::placeholder { color: var(--text-muted); }
.command-caption { margin: .1rem 0 0; color: var(--text-muted); font: 650 .68rem/1.4 var(--font-mono); letter-spacing: .08em; }
.command-list { display: grid; gap: .28rem; max-height: min(48vh, 24rem); overflow: auto; margin: 0; padding: 0; list-style: none; }
.command-list li { min-width: 0; }
.command-list button {
  display: flex;
  align-items: center;
  gap: .7rem;
  width: 100%;
  min-height: 3.25rem;
  padding: .55rem .65rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  text-align: left;
  color: var(--text-body);
  background: transparent;
  cursor: pointer;
}
.command-list button:hover, .command-list button.active {
  border-color: color-mix(in srgb, var(--brand-500) 44%, var(--line));
  background: var(--surface-selected);
}
.command-symbol {
  display: grid;
  place-items: center;
  width: 2rem;
  height: 2rem;
  flex: 0 0 auto;
  border: 1px solid var(--line);
  border-radius: .65rem;
  color: var(--text-brand);
  background: var(--surface-card);
  font-size: 1rem;
}
.command-copy { display: grid; gap: .15rem; min-width: 0; flex: 1; }
.command-copy strong { color: var(--text-heading); font-size: .85rem; }
.command-copy small { overflow: hidden; color: var(--text-muted); font-size: .73rem; text-overflow: ellipsis; white-space: nowrap; }
.command-empty { padding: 1.2rem .6rem; color: var(--text-muted); text-align: center; font-size: .82rem; }
.command-footer { display: flex; flex-wrap: wrap; align-items: center; gap: .45rem .8rem; padding-top: .55rem; border-top: 1px solid var(--line); color: var(--text-muted); font-size: .7rem; }
.command-footer span { display: inline-flex; align-items: center; gap: .25rem; }
.command-page-shortcuts { margin-left: auto; }
@media (max-width: 38rem) {
  .command-trigger { padding-inline: .48rem; }
  .command-trigger kbd { display: none; }
  .command-page-shortcuts { margin-left: 0; }
  .command-copy small { white-space: normal; }
}
@media (prefers-reduced-motion: reduce) {
  .command-trigger { transition: none; }
}
</style>
