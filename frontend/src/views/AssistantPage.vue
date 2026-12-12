<script setup lang="ts">
import { useSessionStore } from '../stores/session'
import AssistantWorkbench from '../components/assistant/AssistantWorkbench.vue'

const session = useSessionStore()
</script>

<template>
  <AssistantWorkbench v-if="session.authenticated" />
  <p v-else role="status">请登录后使用 AI 研究助手。</p>
</template>
