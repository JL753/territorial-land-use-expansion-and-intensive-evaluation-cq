<script setup lang="ts">
import type { AgentPage, Thread } from '../../api/agent'

const title = defineModel<string>('title', { required: true })
const page = defineModel<number>('page', { required: true })
defineProps<{ selected: string | null; threads: AgentPage<Thread> | null; loading: boolean; problem: string; creating: boolean; createProblem: string }>()
const emit = defineEmits<{ select: [id: string]; create: []; refresh: [] }>()
</script>

<template>
  <aside class="assistant-panel assistant-thread-rail" aria-label="会话列表">
    <p class="assistant-kicker">01 / ARCHIVE</p>
    <h3>研究会话</h3>
    <form class="assistant-thread-form" @submit.prevent="emit('create')">
      <label for="assistant-thread-title">新会话标题（选填）</label>
      <input id="assistant-thread-title" v-model="title" name="title" type="text" maxlength="120" placeholder="县域研究" :disabled="creating">
      <button type="submit" data-action="create-thread" :disabled="creating">新建会话</button>
      <p v-if="createProblem" class="assistant-warning" role="alert">{{ createProblem }}</p>
    </form>
    <p v-if="loading" class="assistant-muted" role="status">读取会话列表…</p>
    <p v-else-if="problem" class="assistant-warning" role="alert">{{ problem }} <button type="button" @click="emit('refresh')">重试</button></p>
    <p v-else-if="!threads?.results.length" class="assistant-muted">还没有会话。新建后即可选择范围和提问。</p>
    <template v-else>
      <ol class="assistant-thread-list">
        <li v-for="thread in threads.results" :key="thread.id">
          <button type="button" :data-thread="thread.id" :aria-current="selected === thread.id ? 'true' : undefined" @click="emit('select', thread.id)">
            <span>{{ thread.title }}</span>
            <time :datetime="thread.created_at">{{ thread.created_at.slice(0, 10) }}</time>
          </button>
        </li>
      </ol>
      <div v-if="page > 1 || threads.next" class="assistant-controls" aria-label="会话列表分页">
        <button type="button" :disabled="page <= 1" @click="page--">上一页</button>
        <button type="button" :disabled="!threads.next" @click="threads.next && (page = threads.next)">下一页</button>
      </div>
    </template>
  </aside>
</template>
