export const workspaceNavigation = [
  { path: '/', title: '研究总览', symbol: '⌂', description: '查看活动资料、研究覆盖与最近空间成果', keywords: '首页 工作台 总览 快照 数据态势' },
  { path: '/map', title: '空间探索', symbol: '◎', description: '三维空间 · 浏览三维地球、二维专题地图与区县档案', keywords: '地图 空间 GIS 三维 3D 二维 2D 区县 边界' },
  { path: '/analysis', title: '研究分析', symbol: '⌁', description: '执行建设用地扩张、集约评价与关联分析', keywords: '分析实验室 分析 扩张 建设用地 集约利用 TOPSIS 熵权 运行 计算' },
  { path: '/data', title: '数据中心', symbol: '▤', description: '导入资料、核对冲突、管理数据快照与来源', keywords: '数据 导入 上传 资料 栅格 统计 行政区 划分 冲突 版本 快照' },
  { path: '/reports', title: '报告中心', symbol: '▧', description: '检索已发布成果、查看质量说明并导出报告', keywords: '报告 成果 导出 运行对比 CSV GeoJSON SVG ZIP 结果' },
  { path: '/assistant', title: '渝见 AI', symbol: '✳', description: '基于固定资料和已发布运行开展研究问答', keywords: 'AI 研究助手 问答 排名 对比 人工智能 助手 对话 模型 证据 引用 审批' },
] as const

export type Section = typeof workspaceNavigation[number]['path']
export const defaultPage = { '/':0, '/map':20, '/analysis':11, '/data':8, '/reports':25, '/assistant':27 } as const
export const utilityItems = [
  { page:31, title:'系统管理', symbol:'⚙', description:'服务健康、账户、审批与备份', keywords:'系统管理 服务 数据库 后台任务 账户 健康 备份' },
  { page:34, title:'功能索引', symbol:'⊞', description:'按编号和名称查看全部 33 项功能', keywords:'功能索引 目录' },
] as const
export function sectionOf(page: number): Section {
  if ([20,21,22,24].includes(page)) return '/map'
  if (page >= 11 && page <= 19) return '/analysis'
  if (page >= 2 && page <= 10) return '/data'
  if ([23,25,26,32].includes(page)) return '/reports'
  if (page === 27 || page === 28) return '/assistant'
  return '/'
}
export function utilityOf(page:number) {
  return page === 34 ? 34 : [1,29,30,31,33].includes(page) ? 31 : undefined
}
