<script setup lang="ts">
import { ref } from 'vue'
import { analysisApi } from '../../api/analysis'
import { useAnalysisQuery } from './useAnalysisQuery'

const picked = defineModel<number | null>({ required: true })
defineProps<{ active?: number }>()
const page = ref(1)
const { data, problem, reload } = useAnalysisQuery((signal) => analysisApi.versions(page.value, signal))
</script>

<template>
  <div class="research-actions">
    <label>研究输入快照 <select v-model="picked" name="snapshot_id">
      <option :value="null">活动快照{{ active ? ` #${active}` : '' }}</option>
      <option v-if="picked !== null && !data?.results.some((item) => item.snapshot_id === picked)" :value="picked">历史快照 #{{ picked }}</option>
      <option v-for="item in data?.results.filter((row) => row.snapshot_id !== active || row.snapshot_id === picked) ?? []" :key="item.snapshot_id" :value="item.snapshot_id">
        #{{ item.snapshot_id }} · {{ item.created_at.slice(0, 10) }}{{ item.summary ? ` · ${item.summary.slice(0, 40)}` : '' }}
      </option>
    </select></label>
    <button v-if="page > 1" type="button" @click="page--">上一页快照</button>
    <button v-if="data?.next" type="button" @click="page++">下一页快照</button>
    <span v-if="problem" class="research-warning">{{ problem }} <button type="button" @click="reload">重试</button></span>
    <span class="research-muted">仅选择本次输入，不切换活动目录。</span>
  </div>
</template>
