import { BarChart, HeatmapChart, LineChart, ScatterChart } from 'echarts/charts'
import { DataZoomComponent, GridComponent, LegendComponent, TitleComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([BarChart, LineChart, ScatterChart, HeatmapChart, GridComponent, TooltipComponent, LegendComponent,
  TitleComponent, VisualMapComponent, DataZoomComponent, CanvasRenderer])
export { echarts }
export type ChartKind = 'line' | 'bar' | 'scatter' | 'heatmap'
export interface ChartSeries { type: ChartKind; [key: string]: unknown }
export interface ChartOption { [key: string]: unknown; series?: ChartSeries[] }
