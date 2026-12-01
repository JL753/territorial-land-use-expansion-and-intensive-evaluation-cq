<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ text: string }>()
interface TextBlock { kind: 'paragraph' | 'heading' | 'code'; text: string }
interface ListBlock { kind: 'list'; ordered: boolean; items: string[] }
type Block = TextBlock | ListBlock
interface Span { kind: 'text' | 'strong' | 'code'; text: string }

// Render a small, non-interactive Markdown subset using only Vue text nodes.
// Raw HTML, remote images and model-supplied URLs are never interpreted.
function parseBlocks(text: string): Block[] {
  const blocks: Block[] = []
  let fence: string | null = null
  for (const line of text.split(/\r?\n/)) {
    const marker = /^ {0,3}(`{3,}|~{3,})(.*)$/.exec(line)
    const previous = blocks.at(-1)
    if (fence !== null && previous?.kind === 'code') {
      if (marker?.[1]?.startsWith(fence) && !marker[2]?.trim()) fence = null
      else previous.text += `${line}\n`
    } else if (marker?.[1]) {
      fence = marker[1]
      blocks.push({ kind: 'code', text: '' })
    } else if (!line.trim()) {
      if (previous?.kind === 'paragraph' && !previous.text.endsWith('\n')) previous.text += '\n'
    } else {
      const heading = /^ {0,3}#{1,6}\s+(.+)$/.exec(line)
      const item = /^ {0,3}([-*+]|\d{1,6}\.)\s+(.+)$/.exec(line)
      if (heading?.[1]) blocks.push({ kind: 'heading', text: heading[1] })
      else if (item?.[1] && item[2]) {
        const ordered = item[1].endsWith('.')
        if (previous?.kind === 'list' && previous.ordered === ordered) previous.items.push(item[2])
        else blocks.push({ kind: 'list', ordered, items: [item[2]] })
      } else if (previous?.kind === 'paragraph' && !previous.text.endsWith('\n')) previous.text += `\n${line}`
      else blocks.push({ kind: 'paragraph', text: line })
    }
  }
  return blocks
}

function inline(text: string): Span[] {
  const spans: Span[] = []
  let end = 0
  for (const match of text.matchAll(/\*\*([^*\n]+)\*\*|`([^`\n]+)`/g)) {
    if (match.index > end) spans.push({ kind: 'text', text: text.slice(end, match.index) })
    spans.push({ kind: match[1] ? 'strong' : 'code', text: match[1] ?? match[2] ?? '' })
    end = match.index + match[0].length
  }
  if (end < text.length) spans.push({ kind: 'text', text: text.slice(end) })
  return spans
}

const blocks = computed(() => parseBlocks(props.text))
</script>

<template>
  <div class="assistant-markdown">
    <template v-for="(block, index) in blocks" :key="index">
      <pre v-if="block.kind === 'code'"><code>{{ block.text }}</code></pre>
      <component :is="block.ordered ? 'ol' : 'ul'" v-else-if="block.kind === 'list'">
        <li v-for="(item, row) in block.items" :key="row">
          <component :is="part.kind === 'text' ? 'span' : part.kind" v-for="(part, i) in inline(item)" :key="i">{{ part.text }}</component>
        </li>
      </component>
      <component :is="block.kind === 'heading' ? 'h4' : 'p'" v-else>
        <component :is="part.kind === 'text' ? 'span' : part.kind" v-for="(part, i) in inline(block.text)" :key="i">{{ part.text }}</component>
      </component>
    </template>
  </div>
</template>
