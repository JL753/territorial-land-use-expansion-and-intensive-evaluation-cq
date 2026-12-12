import { onScopeDispose, readonly, shallowRef } from 'vue'
import { defineStore } from 'pinia'
import { onSessionEnded } from '../api/http'

type Tone = 'info' | 'success' | 'warning'

export const useToastStore = defineStore('workbench-toast', () => {
  const notice = shallowRef<{ text: string; tone: Tone } | null>(null)
  function dismiss() { notice.value = null }
  function notify(text: string, tone: Tone = 'info') { notice.value = { text, tone } }
  onScopeDispose(onSessionEnded(dismiss))
  return { notice: readonly(notice), notify, dismiss }
})
