<script setup lang="ts">
import { libraryApi, type Evidence } from '../../api/library'

defineProps<{ items: Evidence[]; open?: boolean }>()

function place(point: Record<string, unknown>) {
  const origin = point.index_origin === 0 ? 1 : 0
  const coordinates = [
    typeof point.sheet === 'string' ? point.sheet : '',
    typeof point.row === 'number' ? `第 ${point.row + origin} 行` : '',
    typeof point.column === 'number' ? `第 ${point.column + origin} 列` : '',
  ].filter(Boolean)
  return coordinates.join(' · ')
}
</script>

<template>
  <details v-if="items.length" class="evidence" :open="open">
    <summary>{{ items.length }} 条来源记录</summary>
    <ol>
      <li v-for="entry in items" :key="entry.id">
        <a :href="libraryApi.fileHref(entry.asset_sha256)" download>下载归档原件 {{ entry.asset_sha256.slice(0, 12) }}…</a>
        <p>{{ place(entry.location) || '见来源位置详情' }}<span v-if="entry.raw_text"> · 原值 {{ entry.raw_text }} {{ entry.raw_unit }}</span></p>
        <p v-if="entry.conversion">{{ entry.conversion }} · {{ entry.rule_version }}</p>
        <details><summary>位置与转换依据</summary><pre>{{ JSON.stringify(entry.location, null, 2) }}</pre></details>
      </li>
    </ol>
  </details>
  <span v-else class="muted">未登记来源记录</span>
</template>
