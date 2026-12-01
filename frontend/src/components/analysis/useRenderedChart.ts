import { onScopeDispose, ref, watch, type Ref } from 'vue'
import type { EChartsType } from 'echarts/core'
import { echarts, type ChartOption } from './echartsSetup'

function canvasUsable(): boolean {
  try {
    const context = document.createElement('canvas').getContext('2d') as { clearRect?: unknown } | null
    return typeof context?.clearRect === 'function'
  } catch { return false }
}

export function useRenderedChart(host: Ref<HTMLElement | null>, option: Ref<ChartOption | null>,
                                 onPoint?: (data: Record<string, unknown>) => void) {
  const rendered = ref(false)
  let chart: EChartsType | undefined, observer: ResizeObserver | undefined, unsupported = false
  function click(params: unknown) {
    const data = (params as { data?: unknown } | undefined)?.data
    if (data && typeof data === 'object' && typeof (data as Record<string, unknown>).region_code === 'string') {
      onPoint?.(data as Record<string, unknown>)
    }
  }
  function render() {
    try {
      if (!host.value || unsupported) return
      if (!chart) {
        if (!canvasUsable()) { unsupported = true; rendered.value = false; return }
        chart = echarts.init(host.value, undefined, { renderer: 'canvas' })
        chart.on('click', click)
        if (typeof ResizeObserver !== 'undefined') {
          observer = new ResizeObserver(() => chart?.resize())
          observer.observe(host.value)
        }
      }
      const spec = option.value
      if (!spec || !spec.series?.length) { rendered.value = false; return }
      chart.setOption(spec as Parameters<EChartsType['setOption']>[0], { notMerge: true, lazyUpdate: true })
      rendered.value = true
    } catch { rendered.value = false }
  }
  watch([host, option], render, { flush: 'post' })
  onScopeDispose(() => { observer?.disconnect(); chart?.off('click', click); try { chart?.dispose() } catch { /* canvas may already be gone */ } })
  return {
    rendered,
    toPng: () => (rendered.value ? chart?.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#0b1725' }) : null),
  }
}
