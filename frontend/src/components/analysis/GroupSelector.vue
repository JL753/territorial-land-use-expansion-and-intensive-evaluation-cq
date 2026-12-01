<script setup lang="ts">
import { analysisApi, type GroupId } from '../../api/analysis'
import { useAnalysisQuery } from './useAnalysisQuery'

const props = defineProps<{ snapshot: number; boundary: number }>()
const selected = defineModel<GroupId | null>({ required: true })
const { data, problem } = useAnalysisQuery((signal) => analysisApi.groups(props.snapshot, props.boundary, signal))
</script>

<template>
  <label>分组集
    <select v-model="selected" name="group_set_id">
      <option :value="null">不分组</option>
      <option v-for="item in data?.results ?? []" :key="item.id" :value="item.id">{{ item.name }} · v{{ item.version }}</option>
    </select>
    <small v-if="problem" class="research-warning">{{ problem }}</small>
    <small v-else-if="selected">来源：{{ data?.results.find((item) => item.id === selected)?.source.title ?? '当前分组不在此区划版本的选项中' }}</small>
  </label>
</template>
